// SPDX-License-Identifier: Zlib
/** \file
 *  \brief Compare descriptors with nanopb C's and round-trip messages through both.
 */
#pragma once

#include <cstddef>
#include <cstdint>
#include <cstdio>
#include <cstring>
#include <span>

#include <pb_common.h>
#include <pb_decode.h>
#include <pb_encode.h>

namespace npbm
{

/** \brief Compare two descriptors field by field with nanopb's field iterator.
 *
 *  Offsets are not compared, as nanopb-mcpp keeps flags, counts and cases
 *  inside the member types, which nanopb C stores as members of their own;
 *  nor are the sizes of submessages, for the same reason (their own
 *  descriptors are compared separately). The data size of a `bytes` field
 *  that is not repeated may be smaller by the padding after its octets,
 *  which nanopb-mcpp leaves out. With `exact_sizes`, the data sizes
 *  of enum fields are compared too (`enum_size=int` matches C enums on the
 *  host).
 *
 *  \return The number of differences found.
 */
inline int compare_descriptors(const char* name, const pb_msgdesc_t* c, const pb_msgdesc_t* cpp,
                               bool exact_sizes)
{
    if (c->field_count != cpp->field_count ||
        c->required_field_count != cpp->required_field_count || c->largest_tag != cpp->largest_tag)
    {
        std::printf("%s: header differs\n", name);
        return 1;
    }
    if (c->field_count == 0)
    {
        return 0;
    }
    // a large zeroed buffer to point the iterators at
    alignas(8) static unsigned char fake[1 << 16];
    pb_field_iter_t a;
    pb_field_iter_t b;
    if (!pb_field_iter_begin(&a, c, fake) || !pb_field_iter_begin(&b, cpp, fake))
    {
        std::printf("%s: no fields\n", name);
        return 1;
    }
    int bad = 0;
    do
    {
        const auto* da = static_cast<unsigned char*>(a.pData);
        const auto* db = static_cast<unsigned char*>(b.pData);
        const long sa = a.pSize != nullptr ? da - static_cast<unsigned char*>(a.pSize) : -1;
        const long sb = b.pSize != nullptr ? db - static_cast<unsigned char*>(b.pSize) : -1;
        const bool is_enum =
            PB_LTYPE(a.type) == PB_LTYPE_VARINT || PB_LTYPE(a.type) == PB_LTYPE_UVARINT;
        // submessages are laid out in another member order, so their sizes differ
        const bool is_submsg = PB_LTYPE_IS_SUBMSG(a.type);
        // C counts the padding after the octets of a bytes field that is not
        // repeated; nanopb-mcpp does not, so that the decoder keeps the bound
        const bool is_unpadded_bytes =
            PB_LTYPE(a.type) == PB_LTYPE_BYTES && PB_HTYPE(a.type) != PB_HTYPE_REPEATED &&
            b.data_size <= a.data_size && a.data_size - b.data_size < sizeof(pb_size_t);
        const bool sizes_ok = a.data_size == b.data_size || (!exact_sizes && is_enum) ||
                              is_submsg || is_unpadded_bytes;
        // the presence flag may sit further from the value in C, after padding
        const bool size_ok = (sa < 0) == (sb < 0);
        if (a.tag != b.tag || a.type != b.type || !sizes_ok || a.array_size != b.array_size ||
            !size_ok || (a.submsg_desc == nullptr) != (b.submsg_desc == nullptr))
        {
            std::printf("%s tag %u: C {type %02x size %u array %u count-offset %ld} "
                        "C++ {tag %u type %02x size %u array %u count-offset %ld}\n",
                        name, static_cast<unsigned>(a.tag), static_cast<unsigned>(a.type),
                        static_cast<unsigned>(a.data_size), static_cast<unsigned>(a.array_size), sa,
                        static_cast<unsigned>(b.tag), static_cast<unsigned>(b.type),
                        static_cast<unsigned>(b.data_size), static_cast<unsigned>(b.array_size),
                        sb);
            ++bad;
        }
        if (!pb_field_iter_next(&b))
        {
            break;
        }
    } while (pb_field_iter_next(&a));
    return bad;
}

/** \brief Print `size` octets at `data` as hex after `prefix`. */
inline void print_hex(const char* prefix, const char* name, const std::uint8_t* data,
                      std::size_t size)
{
    std::printf("%s %s ", prefix, name);
    for (std::size_t i = 0; i < size; ++i)
    {
        std::printf("%02x", data[i]);
    }
    std::printf("\n");
}

/** \brief Round-trip one vector through nanopb C and nanopb-mcpp in both directions.
 *
 *  Both encoders are nanopb's, so the octets must be identical.
 *
 *  \return 1 on a difference, else 0.
 */
template <class Cpp, class C>
int round_trip(const char* name, const pb_msgdesc_t* cdesc, const std::uint8_t* vec,
               std::size_t size)
{
    static C c;
    static Cpp cpp;
    static std::uint8_t c1[Cpp::max_encoded_size + 16];
    static std::uint8_t m1[Cpp::max_encoded_size + 16];
    static std::uint8_t c2[Cpp::max_encoded_size + 16];
    std::memset(&c, 0, sizeof(c));
    pb_istream_t is = pb_istream_from_buffer(vec, size);
    if (!pb_decode(&is, cdesc, &c))
    {
        std::printf("%s: nanopb C cannot decode the vector: %s\n", name, PB_GET_ERROR(&is));
        return 1;
    }
    pb_ostream_t os = pb_ostream_from_buffer(c1, sizeof(c1));
    if (!pb_encode(&os, cdesc, &c))
    {
        std::printf("%s: nanopb C cannot encode: %s\n", name, PB_GET_ERROR(&os));
        return 1;
    }
    const std::size_t n_c1 = os.bytes_written;
    // C -> C++
    if (auto st = nanopb::decode(std::span<const std::uint8_t>(c1, n_c1), cpp); !st)
    {
        std::printf("%s: nanopb-mcpp cannot decode C's encoding: %s\n", name,
                    st.error().c_str());
        return 1;
    }
    auto encoded = nanopb::encode(cpp, m1);
    if (!encoded)
    {
        std::printf("%s: nanopb-mcpp cannot encode: %s\n", name, encoded.error().c_str());
        return 1;
    }
    const std::size_t n_m1 = encoded->size();
    int bad = 0;
    if (n_m1 != n_c1 || std::memcmp(c1, m1, n_c1) != 0)
    {
        std::printf("%s: C -> C++ -> encoding differs\n", name);
        print_hex("C  ", name, c1, n_c1);
        print_hex("C++", name, m1, n_m1);
        ++bad;
    }
    // C++ -> C
    std::memset(&c, 0, sizeof(c));
    is = pb_istream_from_buffer(m1, n_m1);
    if (!pb_decode(&is, cdesc, &c))
    {
        std::printf("%s: nanopb C cannot decode nanopb-mcpp's encoding\n", name);
        return 1;
    }
    os = pb_ostream_from_buffer(c2, sizeof(c2));
    if (!pb_encode(&os, cdesc, &c) || os.bytes_written != n_m1 || std::memcmp(c2, m1, n_m1) != 0)
    {
        std::printf("%s: C++ -> C -> encoding differs\n", name);
        ++bad;
    }
    // the C++ message is equal to itself after another round trip
    static Cpp again;
    if (!nanopb::decode(*encoded, again) || !(again == cpp))
    {
        std::printf("%s: C++ -> C++ differs\n", name);
        ++bad;
    }
    // nanopb-mcpp decodes the vector directly; Python checks the result
    static Cpp direct;
    if (auto st = nanopb::decode(std::span<const std::uint8_t>(vec, size), direct); !st)
    {
        std::printf("%s: nanopb-mcpp cannot decode the vector: %s\n", name,
                    st.error().c_str());
        return 1;
    }
    auto out = nanopb::encode(direct, m1);
    if (!out)
    {
        return 1;
    }
    print_hex("MSG", name, out->data(), out->size());
    return bad;
}

} // namespace npbm
