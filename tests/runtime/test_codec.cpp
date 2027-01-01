// SPDX-License-Identifier: Zlib
/** \file
 *  \brief Encode and decode the fixture messages.
 *
 *  Built once per `enum_size` (`NPBM_ENUM_NANOPB` for `nanopb`) and once per
 *  nanopb configuration. `NPBM_ONLY_32BIT` leaves out the messages
 *  with 64-bit integer fields, for `PB_WITHOUT_64BIT`.
 */
#include <array>
#include <cstddef>
#include <cstdint>
#include <cstring>
#include <limits>
#include <span>
#include <utility>
#include <string_view>
#include <type_traits>

#include "fx/enums/v1/enums.pb.hpp"
#include "fx/inline/v1/inline.pb.hpp"
#include "fx/keywords/v1/keywords.pb.hpp"
#include "fx/nesting/v1/nesting.pb.hpp"
#include "fx/order/v1/cycle.pb.hpp"
#include "fx/order/v1/order.pb.hpp"
#include "fx/text/v1/text.pb.hpp"
#include "fx/user/v1/user.pb.hpp"
#include "nopackage.pb.hpp"
#ifndef NPBM_ONLY_32BIT
#include "fx/maps/v1/maps.pb.hpp"
#include "fx/scalars/v1/scalars.pb.hpp"
#endif
#ifdef NPBM_WITH_WKT
#include "fx/wkt/v1/wkt.pb.hpp"
#endif
#ifdef NPBM_WITH_INTSIZE
#include "fx/intsize/v1/intsize.pb.hpp"
#endif

NANOPB_MCPP_SUPPRESS_DEPRECATED_BEGIN
#include "fx/deprecated/v1/deprecated.pb.hpp"
NANOPB_MCPP_SUPPRESS_DEPRECATED_END

#include <pb_common.h>
#include <pb_decode.h>
#include <pb_encode.h>

#include <nanopb_mcpp/descriptor.hpp>

namespace npbm
{

/** \brief Compare with the operators of the generated code, not those of the test framework. */
template <class A, class B>
bool equal(const A& a, const B& b)
{
    return a == b;
}

} // namespace npbm

#include <boost/ut.hpp>

namespace
{

using namespace boost::ut;
using namespace std::string_view_literals;

/** \brief Encode `in` and decode the octets into `out`; return the encoded size or 0.
 *
 *  Also checks that `encoded_size()`, the sink overload and the size bound
 *  agree with the encoding.
 */
template <class M>
std::size_t round_trip(const M& in, M& out)
{
    static_assert(nanopb::message<M>);
    nanopb::buffer_for<M> buf{};
    static_assert(sizeof(buf) == M::max_encoded_size);
    auto encoded = nanopb::encode(in, buf);
    if (!encoded)
    {
        return 0;
    }
    auto size = nanopb::encoded_size(in);
    if (!size || *size != encoded->size() || encoded->size() > M::max_encoded_size)
    {
        return 0;
    }
#ifndef PB_BUFFER_ONLY
    std::array<std::uint8_t, M::max_encoded_size + 1> again{};
    std::size_t at = 0;
    auto st = nanopb::encode(in,
                             [&](std::span<const std::uint8_t> piece)
                             {
                                 if (piece.size() > again.size() - at)
                                 {
                                     return false;
                                 }
                                 std::memcpy(again.data() + at, piece.data(), piece.size());
                                 at += piece.size();
                                 return true;
                             });
    if (!st || at != encoded->size() || std::memcmp(again.data(), encoded->data(), at) != 0)
    {
        return 0;
    }
#endif
    if (!nanopb::decode(*encoded, out))
    {
        return 0;
    }
    return encoded->size();
}

/** \brief View the characters of `s` as octets. */
std::span<const std::uint8_t> octets(std::string_view s)
{
    return {reinterpret_cast<const std::uint8_t*>(s.data()), s.size()};
}

/** \brief Decode `bytes` into a message of type `M`; return whether it succeeded. */
template <class M>
bool parse(std::string_view bytes)
{
    M m;
    return static_cast<bool>(nanopb::decode(octets(bytes), m));
}

/** \brief Return whether decoding `bytes` into an `M` fails because a `bytes` field is too long. */
template <class M>
bool overflows(std::string_view bytes)
{
    M m;
    const nanopb::status st = nanopb::decode(octets(bytes), m);
    if (st)
    {
        return false;
    }
#ifndef PB_NO_ERRMSG
    return st.error().message() == "bytes overflow"sv;
#else
    return true;
#endif
}

// Messages are constant-initialized; a global needs no constructor.
#ifndef NPBM_ONLY_32BIT
constinit fx::scalars::v1::Holder g_holder;
#endif
constinit fx::text::v1::Text g_text;

#ifndef NPBM_ONLY_32BIT
suite<"scalars"> scalars = []
{
    using fx::scalars::v1::Scalars;
    "extremes round-trip"_test = []
    {
        const Scalars s{
            .f_double = -1.5e300,
            .f_float = 3.25F,
            .f_int32 = std::numeric_limits<std::int32_t>::min(),
            .f_int64 = std::numeric_limits<std::int64_t>::min(),
            .f_uint32 = std::numeric_limits<std::uint32_t>::max(),
            .f_uint64 = std::numeric_limits<std::uint64_t>::max(),
            .f_sint32 = -7,
            .f_sint64 = std::numeric_limits<std::int64_t>::max(),
            .f_fixed32 = 0xDEADBEEF,
            .f_fixed64 = 0x0123456789ABCDEFULL,
            .f_sfixed32 = -2,
            .f_sfixed64 = -3,
            .f_bool = true,
        };
        Scalars t;
        expect(round_trip(s, t) > 0_u);
        expect(npbm::equal(s, t));
        expect(t.f_int64 == std::numeric_limits<std::int64_t>::min());
        expect(Scalars::field_number::f_double == 1_u && Scalars::field_number::f_bool == 13_u);
    };
    "default and empty encoding"_test = []
    {
        constexpr Scalars d{};
        static_assert(d.f_int32 == 0 && !d.f_bool);
        expect(*nanopb::encoded_size(d) == 0_u);
        std::array<std::uint8_t, 1> buf{};
        auto out = nanopb::encode(d, std::span(buf).first(0));
        expect(out.has_value() && out->empty());
        Scalars plain; // default-initialized members start at zero too
        expect(npbm::equal(plain, d));
    };
    "optional presence"_test = []
    {
        fx::scalars::v1::OptionalScalars o;
        expect(!o.f_int32.has_value());
        o.f_int32 = 0;
        o.f_bool = false;
        expect(o.f_int32.has_value()) << "zero is present";
        fx::scalars::v1::OptionalScalars p;
        expect(round_trip(o, p) > 0_u);
        expect(p.f_int32.has_value() && p.f_bool.has_value() && !p.f_double.has_value());
        expect(npbm::equal(o, p));
        p.f_int32.reset();
        expect(!p.f_int32);
    };
    "repeated bounds"_test = []
    {
        fx::scalars::v1::RepeatedScalars r;
        for (std::uint32_t i = 0; i < 4; ++i)
        {
            expect(r.f_uint32.try_push_back(i + 1) != nullptr);
        }
        expect(r.f_uint32.try_push_back(5) == nullptr) << "full";
        expect(r.f_uint32.size() == 4_u && r.f_uint32.capacity() == 4_u);
        r.f_uint32[0] = 10;
        expect(r.f_double.try_push_back(0.5) != nullptr);
        fx::scalars::v1::RepeatedScalars s;
        expect(round_trip(r, s) > 0_u);
        expect(s.f_uint32[0] == 10_u && s.f_uint32[3] == 4_u && s.f_double[0] == 0.5);
        std::uint32_t sum = 0;
        for (auto v : s.f_uint32)
        {
            sum += v;
        }
        expect(sum == 19_u);
        s.f_uint32.pop_back();
        expect(s.f_uint32.size() == 3_u);
        // five unpacked items of field 5 (uint32): one over the bound
        expect(
            !parse<fx::scalars::v1::RepeatedScalars>("\x28\x01\x28\x01\x28\x01\x28\x01\x28\x01"sv));
        expect(parse<fx::scalars::v1::RepeatedScalars>("\x28\x01\x28\x01\x28\x01\x28\x01"sv));
    };
    "oneof"_test = []
    {
        using fx::scalars::v1::OneofScalars;
        using Case = OneofScalars::Value::Case;
        OneofScalars o{.before = 1, .after = 2};
        expect(o.value.which() == Case::none);
        o.value.emplace_f_int64() = -5;
        expect(o.value.which() == Case::f_int64 && *o.value.f_int64() == -5);
        o.value.emplace_f_bool() = true;
        expect(o.value.which() == Case::f_bool);
        expect(o.value.f_int64() == nullptr) << "the last member set wins";
        OneofScalars p;
        expect(round_trip(o, p) > 0_u);
        expect(p.value.f_bool() != nullptr && *p.value.f_bool() && p.before == 1_u &&
               p.after == 2_u);
        expect(npbm::equal(o, p));
        p.value.emplace_f_double();
        expect(*p.value.f_double() == 0.0) << "emplace sets the member to zero";
        p.value.reset();
        expect(p.value.which() == Case::none && p.value.f_double() == nullptr);
        expect(!npbm::equal(o, p));
    };
    "int_size"_test = []
    {
        using fx::scalars::v1::IntSizes;
        static_assert(std::is_same_v<decltype(IntSizes::i8), std::int8_t>);
        static_assert(std::is_same_v<decltype(IntSizes::u16), std::uint16_t>);
        static_assert(
            std::is_same_v<decltype(IntSizes::r16), nanopb::inplace_vector<std::int16_t, 3>>);
        IntSizes i{.i8 = -100, .u16 = 65535, .s32 = -70000, .u8 = 255, .r16 = {-300}, .o8 = -1};
        IntSizes j;
        expect(round_trip(i, j) > 0_u);
        expect(npbm::equal(i, j));
        expect(!parse<IntSizes>("\x08\xc8\x01"sv)) << "200 does not fit int8";
    };
    "fixed_count"_test = []
    {
        fx::scalars::v1::FixedArrays f;
        static_assert(std::is_same_v<decltype(f.values), std::array<std::uint32_t, 3>>);
        f.values[2] = 7;
        f.corners[1].x = -4;
        fx::scalars::v1::FixedArrays g;
        expect(round_trip(f, g) > 0_u);
        expect(g.values[2] == 7_u && g.values[0] == 0_u && g.corners[1].x == -4_i);
    };
    "fixed_count absent from the input"_test = []
    {
        // nanopb's initialization only clears the count of a repeated field,
        // not the elements of a fixed_count array.
        using fx::scalars::v1::FixedArrays;
        FixedArrays f;
        f.values = {1, 2, 3};
        f.corners[1].x = -4;
        expect(nanopb::decode(octets(""sv), f).has_value() >> fatal);
        expect(f == FixedArrays{}) << "decode replaces the arrays";
        f.values = {1, 2, 3};
        f.corners[0].y = 5;
        pb_istream_t stream = pb_istream_from_buffer(nullptr, 0);
        expect(nanopb::decode(stream, f).has_value() >> fatal);
        expect(f == FixedArrays{}) << "the stream overload too";
    };
    "wide descriptor formats"_test = []
    {
        using fx::scalars::v1::Large;
        static Large l;
        static Large m;
        std::array<std::uint8_t, 300> blob{};
        for (std::size_t i = 0; i < blob.size(); ++i)
        {
            blob[i] = static_cast<std::uint8_t>(i);
        }
        expect(l.blob.try_assign_range(blob));
        for (int i = 0; i < 5000; ++i)
        {
            expect((l.flags.try_push_back((i % 3) == 0) != nullptr) >> fatal);
        }
        expect(l.flags.try_push_back(true) == nullptr);
        l.big_tag = 42;
        l.small = 1;
        expect(round_trip(l, m) > 0_u);
        expect(m.blob.size() == 300_u && m.blob[299] == 299 % 256);
        expect(m.flags.size() == 5000_u && m.flags[4998] && !m.flags[4999]);
        expect(m.big_tag == 42_u);
    };
    "submessages and copies"_test = []
    {
        using fx::scalars::v1::Holder;
        Holder h;
        expect(!h.empty);
        h.empty.emplace();
        expect(h.empty.has_value());
        h.scalars.emplace().f_int32 = 9;
        fx::scalars::v1::Point* p = h.points.try_emplace_back();
        expect(p != nullptr);
        p->y = 3;
        expect(h.points.try_emplace_back() != nullptr);
        expect(h.points.try_emplace_back() == nullptr) << "max_count 2";
        Holder g;
        expect(round_trip(h, g) > 0_u);
        expect(g.empty.has_value() && g.scalars->f_int32 == 9_i && g.points[0].y == 3_i);
        expect(!g.optional_scalars);
        Holder c = g;
        expect(c.points.size() == 2_u && npbm::equal(c, g));
        Holder e;
        std::swap(e, c);
        expect(e.points.size() == 2_u && c.points.empty());
        e = {};
        expect(!e.empty && e.points.empty());
        g_holder.empty.emplace();
        expect(g_holder.empty.has_value());
    };
};

suite<"maps"> maps = []
{
    using fx::maps::v1::Maps;
    "round trip and lookup"_test = []
    {
        Maps m;
        expect(m.counters.try_insert_or_assign("a", 1));
        std::int32_t* bb = m.counters.try_emplace("bb");
        expect(bb != nullptr);
        *bb = -2;
        expect(m.names.try_insert_or_assign(7, "seven"sv));
        fx::maps::v1::Item* item = m.items.try_emplace(1ULL << 40);
        expect((item != nullptr) >> fatal);
        item->id = 3;
        expect(item->name.try_assign("x"));
        expect(m.levels.try_insert_or_assign("hi", fx::maps::v1::Level::HIGH));
        constexpr std::array<std::uint8_t, 2> flag{1, 2};
        expect(m.flags.try_insert_or_assign(true, std::span<const std::uint8_t>(flag)));
        Maps n;
        expect(round_trip(m, n) > 0_u);
        expect(npbm::equal(m, n));
        expect(n.counters.size() == 2_u && *n.counters.find("bb") == -2_i);
        expect(*n.names.find(7) == "seven"sv);
        expect(n.items.find(1ULL << 40)->name == "x"sv);
        expect(n.levels.contains("hi"));
        expect(n.flags.find(true)->size() == 2_u);
        int keys = 0;
        for (const auto& [key, value] : n.counters)
        {
            keys += static_cast<int>(key.size()) + value;
        }
        expect(keys == 2_i);
        expect(n.counters.try_emplace("toolong!") == nullptr) << "key over its bound";
        n.counters.clear();
        expect(n.counters.empty());
    };
    "the last value of a key wins"_test = []
    {
        // counters: {"a": 1}, {"b": 2}, {"a": 3}
        constexpr std::string_view wire = "\x0a\x05\x0a\x01"
                                          "a\x10\x01"
                                          "\x0a\x05\x0a\x01"
                                          "b\x10\x02"
                                          "\x0a\x05\x0a\x01"
                                          "a\x10\x03"sv;
        Maps m;
        expect(nanopb::decode(octets(wire), m).has_value());
        expect(m.counters.size() == 2_u) << "one entry per key";
        expect(*m.counters.find("a") == 3_i) << "the last value from the wire";
        expect(*m.counters.find("b") == 2_i);
        expect(m.counters.try_insert_or_assign("c", 4));
        expect(m.counters.size() == 3_u);
    };
    "duplicates count against the bound on the wire"_test = []
    {
        // flags (max_count 2): three entries of key true
        constexpr std::string_view wire = "\x2a\x02\x08\x01\x2a\x02\x08\x01\x2a\x02\x08\x01"sv;
        expect(!parse<Maps>(wire)) << "nanopb rejects the third entry";
    };
    "a bytes value with an odd bound rejects one octet more"_test = []
    {
        // flags: map<bool, bytes>, value max_size 3
        expect(parse<Maps>("\x2a\x07\x08\x01\x12\x03"
                           "abc"sv))
            << "3 octets";
        expect(overflows<Maps>("\x2a\x08\x08\x01\x12\x04"
                               "abcd"sv))
            << "4 octets";
    };
    "repeated bytes in a map value reject one octet more"_test = []
    {
        // chunks: map<int32, Chunks>, Chunks.parts repeated bytes max_size 3
        Maps m;
        expect(nanopb::decode(octets("\x32\x09\x08\x01\x12\x05\x0a\x03"
                                     "abc"sv),
                              m)
                   .has_value())
            << "3 octets";
        expect((m.chunks.find(1) != nullptr) >> fatal);
        expect(m.chunks.find(1)->parts[0].size() == 3_u);
        expect(overflows<Maps>("\x32\x0a\x08\x01\x12\x06\x0a\x04"
                               "abcd"sv))
            << "4 octets";
        expect(overflows<Maps>("\x32\x0a\x08\x01\x12\x06\x0a\x04"
                               "abcd"
                               "\x32\x09\x08\x01\x12\x05\x0a\x03"
                               "abc"sv))
            << "4 octets in a value that a later entry of its key replaces";
    };
};
#endif // NPBM_ONLY_32BIT

suite<"text"> text = []
{
    using fx::text::v1::Text;
    "bounds"_test = []
    {
        Text t;
        expect(t.name.try_assign("0123456789abcde"));
        expect(!t.name.try_assign("0123456789abcdef")) << "one over max_length 15";
        expect(t.name == "0123456789abcde"sv) << "unchanged";
        constexpr std::array<std::uint8_t, 2> two{0, 1};
        expect(t.data.try_assign_range(two));
        expect(!t.data.try_assign_range(octets("0123456789abcdefg"))) << "17 octets";
        expect(t.data.size() == 2_u);
        expect(!t.label);
        t.label = "label";
        expect(t.label.has_value());
        expect(!t.label->try_assign("labelXXX"));
        t.blob.emplace() = {1, 2};
        t.tags = {"one", "two"};
        expect(t.tags.try_emplace_back() != nullptr);
        expect(t.tags.back().try_assign("three"));
        expect(t.tags.try_emplace_back() == nullptr) << "max_count 3";
        expect(!t.tags[1].try_assign("waytoolongtag")) << "item over max_length";
        expect(t.chunks.try_push_back({'a', 'b'}) != nullptr);
        t.key = {'1', '2', '3', '4', '5', '6', '7', '8'};
        expect(t.keys.try_push_back({'a', 'b', 'c', 'd'}) != nullptr);
        expect(t.keys.try_push_back({'w', 'x', 'y', 'z'}) != nullptr);
        expect(t.choice.emplace_choice_text().try_assign("hello"));
        expect(t.choice.which() == Text::Choice::Case::choice_text);
        expect(!t.empty_bound.try_assign("x"));
        Text u;
        expect(round_trip(t, u) > 0_u);
        expect(npbm::equal(t, u));
        expect(u.name == "0123456789abcde"sv && u.label.value_or({}) == "label"sv);
        expect(u.tags[2] == "three"sv && u.keys[1][3] == 'z');
        expect(*u.choice.choice_text() == "hello"sv && u.choice.choice_data() == nullptr);
        u.choice.emplace_choice_data();
        expect(u.choice.which() == Text::Choice::Case::choice_data &&
               u.choice.choice_data()->empty());
    };
    "decoding over the bound"_test = []
    {
        expect(parse<Text>("\x0a\x0f"
                           "0123456789abcde"sv))
            << "15 characters";
        expect(!parse<Text>("\x0a\x10"
                            "0123456789abcdef"sv))
            << "16 characters";
        expect(!parse<Text>("\x12\x11"
                            "0123456789abcdefg"sv))
            << "17 octets, max_size 16";
        expect(!parse<Text>("\x3a\x07"
                            "1234567"sv))
            << "fixed_length 8 with 7 octets";
        expect(!parse<Text>("\x2a\x01"
                            "a"
                            "\x2a\x01"
                            "b"
                            "\x2a\x01"
                            "c"
                            "\x2a\x01"
                            "d"sv))
            << "four tags, max_count 3";
    };
    "bytes with an odd bound reject one octet more"_test = []
    {
        // The members have trailing padding: sizeof counts more octets than the bound.
        static_assert(sizeof(decltype(Text::odd)) > sizeof(pb_size_t) + 5);
        Text t;
        expect(nanopb::decode(octets("\x6a\x05"
                                     "12345"sv),
                              t)
                   .has_value())
            << "5 octets, max_size 5";
        expect(t.odd.size() == 5_u);
        expect(overflows<Text>("\x6a\x06"
                               "123456"sv))
            << "6 octets, max_size 5";
        expect(parse<Text>("\x22\x05"
                           "12345"sv))
            << "optional, 5 octets";
        expect(overflows<Text>("\x22\x06"
                               "123456"sv))
            << "optional, 6 octets, max_size 5";
        expect(parse<Text>("\x72\x03"
                           "123"sv))
            << "oneof member, 3 octets";
        expect(overflows<Text>("\x72\x04"
                               "1234"sv))
            << "oneof member, 4 octets, max_size 3";
    };
    "repeated bytes with an odd bound reject one octet more"_test = []
    {
        // nanopb checks an item against the item size, padding included; decode()
        // checks the bound after nanopb.
        using fx::text::v1::Chunked;
        using fx::text::v1::Envelope;
        static_assert(sizeof(decltype(Chunked::parts)::value_type) > sizeof(pb_size_t) + 3);
        Chunked c;
        expect(nanopb::decode(octets("\x0a\x03"
                                     "abc"
                                     "\x0a\x01"
                                     "d"sv),
                              c)
                   .has_value())
            << "3 octets, max_size 3";
        expect(c.parts.size() == 2_u && c.parts[0].size() == 3_u);
        expect(overflows<Chunked>("\x0a\x01"
                                  "a"
                                  "\x0a\x04"
                                  "abcd"sv))
            << "second item, 4 octets";
        expect(overflows<Chunked>("\x0a\x05"
                                  "abcde"sv))
            << "5 octets: nanopb's own check with PB_FIELD_32BIT, else decode()'s";
        expect(parse<Chunked>("\x12\x03"
                              "abc"
                              "\x12\x03"
                              "def"sv))
            << "fixed_count, 3 octets";
        expect(overflows<Chunked>("\x12\x04"
                                  "abcd"
                                  "\x12\x01"
                                  "e"sv))
            << "fixed_count, 4 octets";
        expect(overflows<Envelope>("\x0a\x06\x0a\x04"
                                   "abcd"sv))
            << "in a submessage";
        expect(overflows<Envelope>("\x12\x03\x0a\x01"
                                   "a"
                                   "\x12\x06\x0a\x04"
                                   "abcd"sv))
            << "in the second item of a repeated submessage";
        expect(overflows<Envelope>("\x1a\x06\x0a\x04"
                                   "abcd"sv))
            << "in a oneof member";
        expect(parse<Envelope>("\x0a\x05\x0a\x03"
                               "abc"
                               "\x1a\x05\x0a\x03"
                               "abc"sv));
    };
    "a repeated bytes item over its bound leaves an empty message"_test = []
    {
        using fx::text::v1::Chunked;
        Chunked c;
        expect(c.parts.try_emplace_back() != nullptr);
        constexpr std::string_view wire = "\x0a\x04"
                                          "abcd"sv;
        expect(!nanopb::decode(octets(wire), c).has_value());
        expect(npbm::equal(c, Chunked{}));
        pb_istream_t is =
            pb_istream_from_buffer(reinterpret_cast<const pb_byte_t*>(wire.data()), wire.size());
        const nanopb::status st = nanopb::decode(is, c);
        expect(!st.has_value());
        expect(npbm::equal(c, Chunked{}));
#ifndef PB_NO_ERRMSG
        expect(st.error().message() == "bytes overflow"sv);
        expect(is.errmsg != nullptr && std::string_view(is.errmsg) == "bytes overflow"sv)
            << "the stream holds the error, as for nanopb's own";
#endif
    };
    "a failed decode leaves an empty message"_test = []
    {
        Text t;
        t.name = "keep";
        expect(t.tags.try_push_back("x") != nullptr);
        constexpr std::string_view four_tags = "\x2a\x01"
                                               "a"
                                               "\x2a\x01"
                                               "b"
                                               "\x2a\x01"
                                               "c"
                                               "\x2a\x01"
                                               "d"sv;
        expect(!nanopb::decode(octets(four_tags), t).has_value());
        expect(npbm::equal(t, Text{}));
        expect(t.tags.size() == 0_u) << "not one above the bound";
        expect(t.tags.try_push_back("y") != nullptr) << "usable again";
    };
    "error reasons"_test = []
    {
        Text t;
        constexpr std::string_view too_long = "\x0a\x10"
                                              "0123456789abcdef";
        auto st = nanopb::decode(octets(too_long), t);
        expect(!st && !st.error().message().empty());
#ifndef PB_NO_ERRMSG
        expect(st.error().message() == "string overflow"sv);
#else
        expect(st.error().message() == "(errmsg disabled)"sv);
#endif
        t.name = "abc";
        std::array<std::uint8_t, 2> small{};
        auto out = nanopb::encode(t, small);
        expect(!out.has_value());
#ifndef PB_NO_ERRMSG
        expect(out.error().message() == "stream full"sv);
#endif
        expect(nanopb::encoded_size(t).value_or(0) == 15_u)
            << "name, and the fixed_length key always";
    };
    "streams"_test = []
    {
        Text t;
        t.name = "stream";
        nanopb::buffer_for<Text> buf{};
        pb_ostream_t os = pb_ostream_from_buffer(buf.data(), buf.size());
        expect(nanopb::encode(t, os).has_value());
        pb_istream_t is = pb_istream_from_buffer(buf.data(), os.bytes_written);
        Text u;
        expect(nanopb::decode(is, u).has_value());
        expect(u.name == "stream"sv);
        pb_istream_t bad = pb_istream_from_buffer(reinterpret_cast<const pb_byte_t*>("\x0a\x05"
                                                                                     "ab"),
                                                  4);
        u.name = "x";
        expect(!nanopb::decode(bad, u).has_value());
        expect(npbm::equal(u, Text{}));
        g_text.name = "g";
        expect(g_text.name == "g"sv);
    };
#ifndef PB_BUFFER_ONLY
    "sink that stops"_test = []
    {
        Text t;
        t.name = "abc";
        auto st = nanopb::encode(t, [](std::span<const std::uint8_t>) { return false; });
        expect(!st.has_value());
    };
#endif
};

suite<"enums"> enums = []
{
    namespace e = fx::enums::v1;
    "helpers"_test = []
    {
        static_assert(nanopb::enum_is_defined(e::Color::BLUE));
        static_assert(!nanopb::enum_is_defined(static_cast<e::Color>(4)));
        static_assert(nanopb::enum_is_defined(e::Sparse::HUNDRED));
        static_assert(!nanopb::enum_is_defined(static_cast<e::Sparse>(6)));
        static_assert(nanopb::enum_is_defined(e::Signed::MINUS_ONE));
        static_assert(nanopb::enum_name(e::Color::GREEN) == "COLOR_GREEN");
        static_assert(nanopb::enum_name(static_cast<e::Color>(9)).empty());
        static_assert(nanopb::enum_name(e::Aliased::UNO) == "ALIASED_ONE", "first name of a value");
        static_assert(nanopb::enum_cast<e::Aliased>("ALIASED_UNO") == e::Aliased::ONE);
        static_assert(nanopb::enum_cast<e::Holder::Mode>("MODE_OFF") == e::Holder::Mode::OFF);
        static_assert(!nanopb::enum_cast<e::Holder::Mode>("OFF").has_value(), ".proto names only");
        static_assert(nanopb::enum_cast<e::Sparse>(5) == e::Sparse::FIVE);
        static_assert(!nanopb::enum_cast<e::Sparse>(6).has_value());
        static_assert(!nanopb::enum_cast<e::Color>(-1).has_value());
        static_assert(nanopb::enum_values<e::Aliased>.size() == 2, "distinct values");
        static_assert(nanopb::enum_values<e::Sparse>[2] == e::Sparse::HUNDRED);
        static_assert(nanopb::enum_name(e::Big::MAX_) == "BIG_MAX", "MAX is a common macro");
        static_assert(nanopb::proto_enum<e::Color> && !nanopb::proto_enum<int>);
        expect(nanopb::enum_name(e::Holder::Mode::OFF) == "MODE_OFF"sv);
    };
    "storage size"_test = []
    {
#ifdef NPBM_ENUM_NANOPB
        static_assert(sizeof(e::Color) == 1 &&
                      std::is_unsigned_v<std::underlying_type_t<e::Color>>);
        static_assert(sizeof(e::Signed) == 1 &&
                      std::is_signed_v<std::underlying_type_t<e::Signed>>);
        static_assert(sizeof(e::Wide) == 4);
        static_assert(sizeof(e::Big) == 4);
#else
        static_assert(std::is_same_v<std::underlying_type_t<e::Color>, int>);
        static_assert(std::is_same_v<std::underlying_type_t<e::Signed>, int>);
#endif
    };
    "round trip and unknown values"_test = []
    {
        e::Holder h{
            .color = e::Color::BLUE,
            .maybe_color = e::Color::UNSPECIFIED,
            .colors = {e::Color::RED},
            .modes = {e::Holder::Mode::OFF},
            .sign = e::Signed::MINUS_ONE,
            .big = e::Big::MAX_,
            .wide = e::Wide::BIG,
        };
        h.pick.emplace_pick_mode() = e::Holder::Mode::ON;
        e::Holder g;
        expect(round_trip(h, g) > 0_u);
        expect(npbm::equal(h, g));
        expect(g.maybe_color.has_value() && g.colors[0] == e::Color::RED);
        expect(g.pick.which() == e::Holder::Pick::Case::pick_mode);
        // color = 300: an unknown value a newer peer may send
#ifdef NPBM_ENUM_NANOPB
        expect(!parse<e::Holder>("\x08\xac\x02"sv)) << "does not fit a 1-octet enum";
#else
        e::Holder u;
        expect(nanopb::decode(octets("\x08\xac\x02"sv), u).has_value());
        expect(static_cast<int>(u.color) == 300_i) << "kept as proto3 requires";
        expect(!nanopb::enum_is_defined(u.color));
#endif
#ifndef PB_WITHOUT_64BIT // nanopb's 32-bit varint decoder truncates instead
        expect(!parse<e::Holder>("\x08\xff\xff\xff\xff\xff\xff\xff\xff\xff\x01"sv))
            << "negative value in an enum without negative values";
#endif
    };
};

suite<"nesting"> nesting = []
{
    namespace n = fx::nesting::v1;
    "nested structs and deep nesting"_test = []
    {
        using Deepest = n::Outer::Middle::Inner::Deepest;
        n::Outer o;
        o.middle.emplace().inner.emplace().deepest.emplace().value = 5;
        expect(o.middle->inner->more.try_emplace_back() != nullptr);
        o.level = Deepest::Level::DEEP;
        o.which.emplace_single().level = Deepest::Level::DEEP;
        expect(o.deepest.try_emplace_back() != nullptr);
        n::Outer p;
        expect(round_trip(o, p) > 0_u);
        expect(npbm::equal(o, p));
        expect(p.middle->inner->deepest->value == 5_u);
        expect(p.middle->inner->more.size() == 1_u);
        expect(p.which.single() != nullptr && p.which.inner() == nullptr);
        n::Sibling s;
        s.middle.emplace().inner.emplace();
        n::Sibling t;
        expect(round_trip(s, t) > 0_u);
        expect(t.middle->inner.has_value());
    };
    "definition order"_test = []
    {
        namespace o = fx::order::v1;
        o::User u{.kind = o::Provider::Part::Kind::ONE};
        u.part.emplace().value = 7;
        o::User v;
        expect(round_trip(u, v) > 0_u);
        expect(npbm::equal(u, v));
        // a cycle between files' nested types: flat structs, named by aliases
        o::Right r;
        r.own.emplace().value = -2;
        r.left.emplace().inner.emplace().value = 3;
        r.left->mode = o::Right::Mode::FAST;
        o::Right s;
        expect(round_trip(r, s) > 0_u);
        expect(npbm::equal(r, s));
        expect(nanopb::enum_name(s.left->mode) == "MODE_FAST"sv);
    };
};

suite<"files"> files = []
{
    "types from another file and package"_test = []
    {
        namespace u = fx::user::v1;
        u::Shape s{.unit = fx::base::v1::Unit::MM};
        expect(s.points.try_push_back({.x = 1}) != nullptr);
        expect(s.anchor.emplace_label().text.try_assign("tag"));
        s.caption = fx::base::v1::Label{.text = "c"};
        u::Shape t;
        expect(round_trip(s, t) > 0_u);
        expect(npbm::equal(s, t));
        expect(t.points[0].x == 1_i && t.unit == fx::base::v1::Unit::MM);
        expect(t.anchor.label()->text == "tag"sv && t.caption->text == "c"sv);
        static_assert(u::Shape::max_encoded_size > fx::base::v1::Label::max_encoded_size);
    };
    "file without package"_test = []
    {
        GlobalMessage g{.kind = GlobalKind::A, .value = -1};
        GlobalMessage h;
        expect(round_trip(g, h) > 0_u);
        expect(npbm::equal(g, h));
    };
    "keywords and macros"_test = []
    {
        using fx::keywords::v1::Keywords;
        Keywords k{
            .class_ = 1,
            .namespace_ = 2,
            .requires_ = 3,
            .NULL_ = 4,
            .auto_ = "abc",
            .template_ = {5},
            .camelCaseName = 7,
            .name_with_123_digits = 8,
        };
        k.union_.emplace_this() = 6;
        Keywords l;
        expect(round_trip(k, l) > 0_u);
        expect(npbm::equal(k, l));
        expect(l.union_.which() == Keywords::Union::Case::this_);
        static_assert(Keywords::field_number::camelCaseName == 15);
        static_assert(Keywords::field_number::class_ == 1);
    };
    "inline options"_test = []
    {
        fx::inline_::v1::Inline i{.name = "sixteen-chars-ok", .values = {1, 2, 3}};
        expect(!i.name.try_assign("seventeen-chars!!"));
        expect(i.values.try_push_back(4) == nullptr);
        static_assert(std::is_same_v<decltype(i.id), std::array<std::uint8_t, 6>>);
    };
    "deprecated elements"_test = []
    {
        NANOPB_MCPP_SUPPRESS_DEPRECATED_BEGIN
        fx::deprecated::v1::User u{.old_field = 1, .partly = fx::deprecated::v1::Partly::OLD};
        u.old_message.emplace().value = 2;
        fx::deprecated::v1::User v;
        expect(round_trip(u, v) > 0_u);
        expect(v.old_field == 1_u && v.old_message->value == 2_u);
        NANOPB_MCPP_SUPPRESS_DEPRECATED_END
    };
};

#ifdef NPBM_WITH_WKT
suite<"well-known types"> wkt = []
{
    "event"_test = []
    {
        fx::wkt::v1::Event e;
        e.at = {{.seconds = 1700000000}};
        e.lasted.emplace().nanos = 5;
        e.nothing.emplace();
        expect(e.mask.emplace().paths.try_push_back("a.b") != nullptr);
        expect(e.detail.emplace().type_url.try_assign("type.googleapis.com/x.Y"));
        e.detail->value = {0x08, 0x01};
        e.count = {{.value = 3}};
        expect(e.note.emplace().value.try_assign("n"));
        fx::wkt::v1::Event f;
        expect(round_trip(e, f) > 0_u);
        expect(npbm::equal(e, f));
        expect(f.at->seconds == 1700000000 && f.lasted->nanos == 5_i && f.nothing.has_value());
        expect(f.mask->paths[0] == "a.b"sv && f.detail->value.size() == 2_u);
        expect(f.count->value == 3_u && f.note->value == "n"sv && !f.flag);
    };
};
#endif

#ifdef NPBM_WITH_INTSIZE
suite<"enum_intsize"> intsize = []
{
    "bases"_test = []
    {
        namespace i = fx::intsize::v1;
#ifdef NPBM_ENUM_NANOPB
        static_assert(std::is_same_v<std::underlying_type_t<i::Sized>, std::uint16_t>);
        static_assert(std::is_same_v<std::underlying_type_t<i::Tiny>, std::int8_t>);
        static_assert(std::is_same_v<std::underlying_type_t<i::Growing>, std::uint32_t>);
#else
        static_assert(std::is_same_v<std::underlying_type_t<i::Sized>, int>);
#endif
        i::Holder h{.tiny = i::Tiny::MINUS, .growing = {i::Growing::ONE}};
        i::Holder g;
        expect(round_trip(h, g) > 0_u);
        expect(npbm::equal(h, g));
    };
};
#endif

#ifdef PB_FIELD_32BIT
suite<"descriptor_32bit"> descriptor_32bit = []
{
    "data size and count above 65535"_test = []
    {
        // Without PB_FIELD_32BIT, width() fails the constant evaluation here
        // (runtime.field32.required); with it, nanopb reads the sizes whole.
        namespace d = nanopb::mcpp_detail;
        static constexpr d::FieldDesc fd[] = {
            {1, PB_ATYPE_STATIC | PB_HTYPE_REPEATED | PB_LTYPE_BYTES, 4, 4, 70000, 70001},
        };
        static constexpr auto fi = d::pack_field_info<d::field_info_words(fd)>(fd);
        static_assert(d::width(fd[0]) == 8);
        static constexpr pb_msgdesc_t desc = {.field_info = fi.words,
                                              .submsg_info = nullptr,
                                              .default_value = nullptr,
                                              .field_callback = nullptr,
                                              .field_count = 1,
                                              .required_field_count = 0,
                                              .largest_tag = 1};
        std::uint32_t storage[2]{};
        pb_field_iter_t iter{};
        expect(pb_field_iter_begin(&iter, &desc, storage));
        expect(iter.tag == 1_u);
        expect(iter.data_size == 70000_u && iter.array_size == 70001_u);
    };
};
#endif

} // namespace

int main()
{
    return static_cast<int>(boost::ut::cfg<>.run());
}
