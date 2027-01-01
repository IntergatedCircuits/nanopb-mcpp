// SPDX-License-Identifier: Zlib
/** \file
 *  \brief Pack nanopb message descriptors at compile time.
 *
 *  Included by generated sources only. They give each field's offset in the
 *  message with `offsetof`; the functions here add the offsets inside the
 *  member types, take the sizes with `sizeof`, and pack the result into the
 *  `field_info` words that `pb_common.c` reads, choosing for each field the
 *  narrowest of the four formats of `pb.h`.
 */
#ifndef NANOPB_MCPP_DESCRIPTOR_HPP
#define NANOPB_MCPP_DESCRIPTOR_HPP

#include <cstddef>
#include <cstdint>

#include <array>
#include <type_traits>

#include <nanopb_mcpp/config.hpp>
#include <nanopb_mcpp/runtime.hpp>
#include <pb.h>

namespace nanopb::inline mcpp_v1::mcpp_detail
{

/** \brief Describe one field before it is packed into `field_info` words. */
struct FieldDesc
{
    std::uint32_t tag;
    pb_type_t type;
    std::uint32_t data_offset;
    std::uint32_t size_offset;
    std::uint32_t data_size;
    std::uint32_t array_size;
};

/** \brief Hold the packed `field_info` words of one message. */
template <std::size_t WORDS>
struct FieldInfo
{
    std::uint32_t words[WORDS];
};

/** \brief Fail the constant evaluation of a descriptor that nanopb cannot hold. */
void field_does_not_fit_any_descriptor_format(); // NOLINT: never defined on purpose

/** \brief Fail the constant evaluation of a field whose size or count needs `PB_FIELD_32BIT`.
 *
 *  Without `PB_FIELD_32BIT`, `pb_size_t` has 16 bits and nanopb reads the
 *  data size and the array size of a field into it, so a larger value
 *  would come back truncated.
 */
void field_size_or_count_needs_PB_FIELD_32BIT(); // NOLINT: never defined on purpose

/** \brief Return whether `value` fits `bits` bits. */
constexpr bool fits(std::uint32_t value, unsigned bits) noexcept
{
    return bits >= 32 || value < (std::uint32_t{1} << bits);
}

/** \brief Return the smallest descriptor width in words that holds `f`. */
constexpr unsigned width(const FieldDesc& f)
{
    if (fits(f.tag, 6) && fits(f.data_offset, 8) && fits(f.size_offset, 4) &&
        fits(f.data_size, 4) && f.array_size == 1)
    {
        return 1;
    }
    if (fits(f.tag, 10) && fits(f.data_offset, 16) && fits(f.size_offset, 4) &&
        fits(f.data_size, 12) && fits(f.array_size, 12))
    {
        return 2;
    }
    if (fits(f.tag, 16) && fits(f.data_offset, 16) && fits(f.size_offset, 8) &&
        fits(f.data_size, 16) && fits(f.array_size, 16))
    {
        return 4;
    }
    if (!fits(f.size_offset, 8) || !fits(f.tag, 30))
    {
        field_does_not_fit_any_descriptor_format();
    }
    if constexpr (sizeof(pb_size_t) < 4)
    {
        if (!fits(f.data_size, 16) || !fits(f.array_size, 16))
        {
            field_size_or_count_needs_PB_FIELD_32BIT();
        }
    }
    return 8;
}

/** \brief Count the `field_info` words for `fields`, the terminating word included. */
template <std::size_t N>
constexpr std::size_t field_info_words(const FieldDesc (&fields)[N])
{
    std::size_t words = 1;
    for (const auto& field : fields)
    {
        words += width(field);
    }
    return words;
}

/** \brief Pack `fields` into the `field_info` format of `pb.h`.
 *
 *  Each field takes the narrowest of the 1, 2, 4 and 8 word formats that
 *  `PB_FIELDINFO_1` to `PB_FIELDINFO_8` define; the runtime reads the width
 *  of each field from its first word.
 */
template <std::size_t WORDS, std::size_t N>
constexpr FieldInfo<WORDS> pack_field_info(const FieldDesc (&fields)[N])
{
    FieldInfo<WORDS> out{};
    std::size_t pos = 0;
    for (const auto& field : fields)
    {
        const std::uint32_t type = field.type;
        switch (width(field))
        {
        case 1:
            out.words[pos++] = 0U | ((field.tag << 2) & 0xFFU) | (type << 8) |
                               ((field.data_offset & 0xFFU) << 16) |
                               ((field.size_offset & 0x0FU) << 24) |
                               ((field.data_size & 0x0FU) << 28);
            break;
        case 2:
            out.words[pos++] = 1U | ((field.tag << 2) & 0xFFU) | (type << 8) |
                               ((field.array_size & 0xFFFU) << 16) |
                               ((field.size_offset & 0x0FU) << 28);
            out.words[pos++] = (field.data_offset & 0xFFFFU) | ((field.data_size & 0xFFFU) << 16) |
                               ((field.tag & 0x3C0U) << 22);
            break;
        case 4:
            out.words[pos++] = 2U | ((field.tag << 2) & 0xFFU) | (type << 8) |
                               ((field.array_size & 0xFFFFU) << 16);
            out.words[pos++] = (field.size_offset & 0xFFU) | ((field.tag << 2) & 0xFFFFFF00U);
            out.words[pos++] = field.data_offset;
            out.words[pos++] = field.data_size;
            break;
        default:
            out.words[pos++] = 3U | ((field.tag << 2) & 0xFFU) | (type << 8);
            out.words[pos++] = (field.size_offset & 0xFFU) | ((field.tag << 2) & 0xFFFFFF00U);
            out.words[pos++] = field.data_offset;
            out.words[pos++] = field.data_size;
            out.words[pos++] = field.array_size;
            pos += 3;
            break;
        }
    }
    return out;
}

/** \brief Return the data size of a field stored as one `Member`.
 *
 *  nanopb checks the length of a `bytes` field against its data size, so
 *  for an `inplace_bytes` member it is the offset of the octets plus their
 *  number, without the trailing padding that `sizeof` would count; else it
 *  is `sizeof(Member)`. Only fields that are not repeated may use it: the
 *  data size of a repeated field is also the distance between its items.
 */
template <class Member>
constexpr std::uint32_t data_size() noexcept
{
    if constexpr (is_inplace_bytes<Member>::value)
    {
        return static_cast<std::uint32_t>(access::vector_items_offset<Member>() +
                                          access::vector_items_size<Member>());
    }
    else
    {
        return static_cast<std::uint32_t>(sizeof(Member));
    }
}

/** \brief Describe a field without presence, count or tag, stored as `Member` at `offset`. */
template <class Member>
constexpr FieldDesc single_field(std::uint32_t tag, pb_type_t type, std::size_t offset) noexcept
{
    return {
        .tag = tag,
        .type = type,
        .data_offset = static_cast<std::uint32_t>(offset),
        .size_offset = 0,
        .data_size = data_size<Member>(),
        .array_size = 1,
    };
}

/** \brief Describe a field with presence, stored as `nanopb::optional` at `offset`. */
template <class Optional>
constexpr FieldDesc optional_field(std::uint32_t tag, pb_type_t type, std::size_t offset) noexcept
{
    constexpr std::size_t value = access::optional_value_offset<Optional>();
    return {
        .tag = tag,
        .type = type,
        .data_offset = static_cast<std::uint32_t>(offset + value),
        .size_offset = static_cast<std::uint32_t>(value),
        .data_size = data_size<typename Optional::value_type>(),
        .array_size = 1,
    };
}

/** \brief Describe a repeated field, stored as `nanopb::inplace_vector` at `offset`. */
template <class Vector>
constexpr FieldDesc repeated_field(std::uint32_t tag, pb_type_t type, std::size_t offset) noexcept
{
    constexpr std::size_t items = access::vector_items_offset<Vector>();
    constexpr std::size_t count = access::vector_count_offset<Vector>();
    static_assert(count < items, "the count of a repeated field must precede its items");
    return {
        .tag = tag,
        .type = type,
        .data_offset = static_cast<std::uint32_t>(offset + items),
        .size_offset = static_cast<std::uint32_t>(items - count),
        .data_size = sizeof(typename Vector::value_type),
        .array_size = static_cast<std::uint32_t>(Vector::capacity()),
    };
}

/** \brief Describe a map field, stored as `nanopb::inplace_map` at `offset`. */
template <class Map>
constexpr FieldDesc map_field(std::uint32_t tag, pb_type_t type, std::size_t offset) noexcept
{
    constexpr std::size_t items = access::map_items_offset<Map>();
    constexpr std::size_t count = access::map_count_offset<Map>();
    static_assert(count < items, "the count of a map field must precede its entries");
    return {
        .tag = tag,
        .type = type,
        .data_offset = static_cast<std::uint32_t>(offset + items),
        .size_offset = static_cast<std::uint32_t>(items - count),
        .data_size = sizeof(typename Map::value_type),
        .array_size = static_cast<std::uint32_t>(Map::capacity()),
    };
}

/** \brief Describe a `fixed_count` repeated field, stored as `std::array` at `offset`. */
template <class Array>
constexpr FieldDesc fixed_array_field(std::uint32_t tag, pb_type_t type,
                                      std::size_t offset) noexcept
{
    static_assert(sizeof(Array) == sizeof(typename Array::value_type) * std::tuple_size_v<Array>,
                  "std::array has padding");
    return {
        .tag = tag,
        .type = type,
        .data_offset = static_cast<std::uint32_t>(offset),
        .size_offset = 0,
        .data_size = sizeof(typename Array::value_type),
        .array_size = static_cast<std::uint32_t>(std::tuple_size_v<Array>),
    };
}

/** \brief Describe the member of type `Member` of the oneof class `Oneof` stored at `offset`. */
template <class Oneof, class Member>
constexpr FieldDesc oneof_field(std::uint32_t tag, pb_type_t type, std::size_t offset) noexcept
{
    constexpr std::size_t which = access::oneof_case_offset<Oneof>();
    constexpr std::size_t data = access::oneof_union_offset<Oneof>();
    static_assert(which < data, "the case of a oneof must precede its union");
    return {
        .tag = tag,
        .type = type,
        .data_offset = static_cast<std::uint32_t>(offset + data),
        .size_offset = static_cast<std::uint32_t>(data - which),
        .data_size = data_size<Member>(),
        .array_size = 1,
    };
}

/** \brief Describe the key field of the entries of map type `Map`. */
template <class Map>
constexpr FieldDesc map_key_field(pb_type_t type) noexcept
{
    using entry = Map::value_type;
    return {
        .tag = 1,
        .type = type,
        .data_offset = static_cast<std::uint32_t>(access::entry_key_offset<entry>()),
        .size_offset = 0,
        .data_size = data_size<typename Map::key_type>(),
        .array_size = 1,
    };
}

/** \brief Describe the value field of the entries of map type `Map`. */
template <class Map>
constexpr FieldDesc map_value_field(pb_type_t type) noexcept
{
    using entry = Map::value_type;
    return {
        .tag = 2,
        .type = type,
        .data_offset = static_cast<std::uint32_t>(access::entry_value_offset<entry>()),
        .size_offset = 0,
        .data_size = data_size<typename Map::mapped_type>(),
        .array_size = 1,
    };
}

/** \brief Check the layout that nanopb expects of a `bytes` member type.
 *
 *  The count and the octets of `Bytes`, an `inplace_bytes`, are where
 *  `PB_BYTES_ARRAY_T` has them, and the octets have no padding.
 */
template <class Bytes>
constexpr bool bytes_layout_ok() noexcept
{
    return access::vector_count_offset<Bytes>() == offsetof(pb_bytes_array_t, size) &&
           access::vector_items_offset<Bytes>() == offsetof(pb_bytes_array_t, bytes) &&
           access::vector_items_size<Bytes>() == Bytes::capacity();
}

} // namespace nanopb::inline mcpp_v1::mcpp_detail

#endif // NANOPB_MCPP_DESCRIPTOR_HPP
