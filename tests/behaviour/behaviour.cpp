// SPDX-License-Identifier: Zlib
/** \file
 *  \brief Pin the documented behaviour of the member types and the runtime functions.
 *
 *  Each test states one behaviour that `docs/reference/generated-api.rst`
 *  documents: the bounds, the result of a failure, the state an object is
 *  left in, and the behaviour of nanopb's encoder and decoder that differs
 *  from protobuf (`API-PROPOSAL.md` section 5, the rows marked unchanged).
 *  The compile-time rejections are build tests in `must_fail.cpp`.
 *
 *  `NANOPB_MCPP_ASSERT` counts the violated preconditions (`assert_hook.hpp`).
 */
#include <algorithm>
#include <array>
#include <cstddef>
#include <cstdint>
#include <span>
#include <utility>
#include <string_view>
#include <type_traits>

#include "behaviour/v1/behaviour.pb.hpp"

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
using behaviour::v1::Mode;
using behaviour::v1::ModeOnly;
using behaviour::v1::Point;
using behaviour::v1::Record;

/** \brief View the characters of `s` as octets. */
std::span<const std::uint8_t> octets(std::string_view s)
{
    return {reinterpret_cast<const std::uint8_t*>(s.data()), s.size()};
}

/** \brief Return the number of assertions that `f` triggers. */
template <class F>
int asserts(F&& f)
{
    const int before = npbm::assertions;
    f();
    return npbm::assertions - before;
}

/** \brief Return a record with every field set. */
Record full()
{
    Record r{
        .name = "abc",
        .blob = {1},
        .values = {1, 2},
        .points = {{.x = 1}},
        .offset = 0,
        .origin = Point{.y = 2},
        .labels = {{"a", 1}},
        .serial = {9, 9, 9, 9},
        .triple = {1, 2, 3},
        .mode = Mode::ON,
        .small = -5,
        .unpacked = {7},
    };
    r.choice.emplace_number() = 4;
    return r;
}

/** \brief Decode `wire` into a full record; return whether it succeeded and the record. */
std::pair<bool, Record> decode_into_full(std::string_view wire)
{
    Record r = full();
    const bool ok = nanopb::decode(octets(wire), r).has_value();
    return {ok, r};
}

suite<"strings"> strings = []
{
    "try_assign over the bound fails and keeps the value"_test = []
    {
        Record r{.name = "keep"};
        expect(r.name.try_assign("1234567"));
        expect(!r.name.try_assign("12345678"));
        expect(r.name == "1234567"sv);
    };
    "try_append over the bound fails and keeps the value"_test = []
    {
        Record r{.name = "abcd"};
        expect(!r.name.try_append("efgh"));
        expect(r.name == "abcd"sv);
    };
    "a value with an embedded NUL is refused"_test = []
    {
        Record r{.name = "keep"};
        expect(!r.name.try_assign("a\0b"sv));
        expect(r.name == "keep"sv);
    };
    "a decoded NUL cuts the string (nanopb)"_test = []
    {
        Record r;
        expect(nanopb::decode(octets("\x0a\x03"
                                     "a\0b"sv),
                              r)
                   .has_value());
        expect(r.name == "a"sv) << "the octets after the NUL are not part of the value";
    };
    "UTF-8 is not validated (nanopb)"_test = []
    {
        Record r;
        expect(nanopb::decode(octets("\x0a\x02\xff\xfe"sv), r).has_value());
        expect(r.name.size() == 2_u);
    };
};

// A bytes field and a repeated field of 8-bit integers have distinct types.
using Blob = decltype(Record::blob);
using Octets = decltype(Record::octets);
static_assert(std::is_same_v<Blob, nanopb::inplace_bytes<4>>);
static_assert(std::is_same_v<Octets, nanopb::inplace_vector<std::uint8_t, 4>>);
static_assert(!std::is_same_v<Blob, Octets>);

suite<"bytes"> bytes = []
{
    "try_assign_range over the bound fails and keeps the value"_test = []
    {
        Record r{.blob = {1, 2}};
        constexpr std::array<std::uint8_t, 5> five{1, 2, 3, 4, 5};
        expect(!r.blob.try_assign_range(five));
        expect(r.blob.size() == 2_u && r.blob[1] == 2_u);
    };
    "try_resize zero-fills and refuses more than the bound"_test = []
    {
        Record r{.blob = {1}};
        r.blob.data()[1] = 0xEE;
        expect(r.blob.try_resize(3));
        expect(r.blob[1] == 0_u && r.blob[2] == 0_u);
        expect(!r.blob.try_resize(5));
        expect(r.blob.size() == 3_u);
    };
    "fixed_length bytes are always encoded (nanopb)"_test = []
    {
        const Record r{};
        static_assert(std::is_same_v<decltype(r.serial), std::array<std::uint8_t, 4>>);
        nanopb::buffer_for<Record> buf{};
        auto out = nanopb::encode(r, buf);
        expect(out.has_value() && out->size() == 11_u) << "serial: 4 zero octets, triple: 3 zeros";
        const std::array<std::uint8_t, 6> want{0x42, 4, 0, 0, 0, 0};
        expect(std::equal(want.begin(), want.end(), out->begin()));
    };
    "fixed_length bytes of another length reject the message (nanopb)"_test = []
    {
        auto [ok, r] = decode_into_full("\x42\x03\x01\x02\x03"sv);
        expect(!ok && npbm::equal(r, Record{}));
    };
};

suite<"repeated"> repeated = []
{
    "try_push_back on a full field fails and keeps the items"_test = []
    {
        Record r{.values = {1, 2, 3}};
        expect(r.values.try_push_back(4) == nullptr);
        expect(r.values.try_emplace_back() == nullptr);
        expect(r.values.size() == 3_u && r.values[2] == 3_u);
    };
    "try_emplace_back appends a zero item"_test = []
    {
        Record r;
        Point* p = r.points.try_emplace_back();
        expect(p != nullptr && p->x == 0_i && p->y == 0_i);
    };
    "capacity() is the bound; there is no reserve()"_test = []
    {
        Record r;
        expect(r.values.capacity() == 3_u && decltype(r.values)::max_size() == 3_u);
    };
    "unchecked access calls the assertion hook"_test = []
    {
        Record r{.values = {1}};
        expect(asserts([&] { static_cast<void>(r.values[1]); }) == 1_i);
        expect(asserts([&] { static_cast<void>(r.values[0]); }) == 0_i);
        r.values.clear();
        expect(asserts([&] { r.values.pop_back(); }) == 1_i);
        expect(r.values.empty()) << "pop_back on empty does nothing";
        expect(asserts([&] { r.values.erase(r.values.begin()); }) == 1_i);
        expect(r.values.empty());
    };
    "fixed_count fields hold exactly the bound (nanopb)"_test = []
    {
        static_assert(std::is_same_v<decltype(Record::triple), std::array<std::uint32_t, 3>>);
        auto [ok, r] = decode_into_full("\x4a\x02\x01\x02"sv);
        expect(!ok && npbm::equal(r, Record{})) << "two items for a fixed_count of three";
    };
    "repeated scalars are encoded packed, also with packed=false (nanopb)"_test = []
    {
        const Record r{.unpacked = {1, 2}};
        nanopb::buffer_for<Record> buf{};
        auto out = nanopb::encode(r, buf);
        expect(out.has_value());
        const std::array<std::uint8_t, 4> packed{0x72, 2, 1, 2};
        expect(std::search(out->begin(), out->end(), packed.begin(), packed.end()) != out->end());
        Record d;
        expect(nanopb::decode(octets("\x70\x01\x70\x02"sv), d).has_value()) << "both forms decode";
        expect(d.unpacked.size() == 2_u);
    };
};

suite<"optional"> optionals = []
{
    "presence is separate from the value"_test = []
    {
        Record r;
        expect(!r.offset && !r.origin);
        r.offset = 0;
        expect(r.offset.has_value()) << "zero is present";
        r.origin.emplace();
        expect(r.origin.has_value() && r.origin->x == 0_i);
        nanopb::buffer_for<Record> buf{};
        auto out = nanopb::encode(r, buf);
        Record d;
        expect(out.has_value() && nanopb::decode(*out, d).has_value());
        expect(d.offset.has_value() && *d.offset == 0_i && d.origin.has_value());
    };
    "dereferencing an absent value calls the assertion hook"_test = []
    {
        Record r;
        expect(asserts([&] { static_cast<void>(*r.offset); }) == 1_i);
        expect(asserts([&] { static_cast<void>(r.origin->x); }) == 1_i);
        expect(r.offset.value_or(7) == 7_i);
    };
    "reset() makes the value absent and zero"_test = []
    {
        Record r{.offset = 5};
        r.offset.reset();
        expect(!r.offset && npbm::equal(r, Record{}));
    };
};

suite<"maps"> maps = []
{
    "try_emplace on a full map returns nullptr and keeps the map"_test = []
    {
        Record r{.labels = {{"a", 1}, {"b", 2}}};
        expect(r.labels.try_emplace("c") == nullptr);
        expect(!r.labels.try_insert_or_assign("c", 3));
        expect(r.labels.size() == 2_u && !r.labels.contains("c"));
    };
    "try_emplace keeps the value of a present key"_test = []
    {
        Record r{.labels = {{"a", 1}}};
        std::int32_t* v = r.labels.try_emplace("a");
        expect(v != nullptr && *v == 1_i);
    };
    "a key over its bound or with NUL is refused"_test = []
    {
        Record r;
        expect(r.labels.try_emplace("12345678") == nullptr);
        expect(r.labels.try_emplace("a\0"sv) == nullptr);
        expect(r.labels.empty());
    };
    "find() of an absent key returns nullptr; there is no at()"_test = []
    {
        const Record r{.labels = {{"a", 1}}};
        expect(r.labels.find("b") == nullptr);
    };
    "erase() keeps the order of the other entries"_test = []
    {
        Record r{.labels = {{"a", 1}, {"b", 2}}};
        expect(r.labels.erase("a") == 1_u);
        expect(r.labels.begin()->key() == "b"sv);
    };
    "the last value of a key on the wire wins, once"_test = []
    {
        // labels: {"a": 1}, {"a": 2}
        Record r;
        expect(nanopb::decode(octets("\x3a\x05\x0a\x01"
                                     "a\x10\x01"
                                     "\x3a\x05\x0a\x01"
                                     "a\x10\x02"sv),
                              r)
                   .has_value());
        expect(r.labels.size() == 1_u && *r.labels.find("a") == 2_i);
        expect(r.labels.try_emplace("b") != nullptr) << "the duplicate takes no capacity";
    };
    "a key repeated beyond the bound rejects the message (nanopb)"_test = []
    {
        // three entries of key "a"; the map holds two
        auto [ok, r] = decode_into_full("\x3a\x05\x0a\x01"
                                        "a\x10\x01"
                                        "\x3a\x05\x0a\x01"
                                        "a\x10\x02"
                                        "\x3a\x05\x0a\x01"
                                        "a\x10\x03"sv);
        expect(!ok && npbm::equal(r, Record{}));
    };
};

suite<"oneof"> oneofs = []
{
    "emplace selects a zero member; the other accessors return nullptr"_test = []
    {
        Record r;
        expect(r.choice.which() == Record::Choice::Case::none);
        r.choice.emplace_text() = "x";
        expect(r.choice.which() == Record::Choice::Case::text && r.choice.number() == nullptr);
        std::uint32_t& n = r.choice.emplace_number();
        expect(n == 0_u && r.choice.text() == nullptr);
        r.choice.reset();
        expect(r.choice.which() == Record::Choice::Case::none);
    };
};

suite<"enums"> enums = []
{
    "names are those of the .proto file"_test = []
    {
        static_assert(nanopb::enum_name(Mode::ON) == "MODE_ON");
        static_assert(nanopb::enum_cast<Mode>("MODE_OFF") == Mode::OFF);
        static_assert(!nanopb::enum_cast<Mode>("OFF").has_value());
    };
    "a value that does not fit the enum's storage rejects the message (nanopb)"_test = []
    {
        static_assert(sizeof(Mode) == 1, "enum_size=nanopb: the smallest base");
        auto [ok, r] = decode_into_full("\x50\xac\x02"sv); // mode = 300
        expect(!ok && npbm::equal(r, Record{}));
    };
    "an unknown value that fits is kept"_test = []
    {
        Record r;
        expect(nanopb::decode(octets("\x50\x07"sv), r).has_value());
        expect(static_cast<int>(r.mode) == 7_i && !nanopb::enum_is_defined(r.mode));
    };
    "max_encoded_size counts the declared values only (nanopb)"_test = []
    {
        static_assert(ModeOnly::max_encoded_size == 2);
        const ModeOnly m{.mode = static_cast<Mode>(200)};
        nanopb::buffer_for<ModeOnly> buf{};
        auto out = nanopb::encode(m, buf);
        expect(!out.has_value()) << "200 takes two octets";
        expect(nanopb::encoded_size(m).value_or(0) == 3_u);
    };
};

suite<"integers"> integers = []
{
    "an int_size field has the narrow type"_test = []
    {
        static_assert(std::is_same_v<decltype(Record::small), std::int8_t>);
    };
    "a value over the narrow type rejects the message (nanopb)"_test = []
    {
        auto [ok, r] = decode_into_full("\x68\xc8\x01"sv); // small = 200
        expect(!ok && npbm::equal(r, Record{}));
    };
    "a varint too wide for uint32 rejects the message (nanopb)"_test = []
    {
        auto [ok, r] = decode_into_full("\x58\x80\x80\x80\x80\x10"sv); // number = 2^32
        expect(!ok && npbm::equal(r, Record{}));
    };
};

suite<"encode"> encode = []
{
    "a short buffer gives an error result"_test = []
    {
        const Record r = full();
        std::array<std::uint8_t, 4> small{};
        auto out = nanopb::encode(r, small);
        expect(!out.has_value());
#ifndef PB_NO_ERRMSG
        expect(out.error().message() == "stream full"sv);
#endif
    };
    "buffer_for holds the largest encoding"_test = []
    {
        const Record r = full();
        nanopb::buffer_for<Record> buf{};
        auto out = nanopb::encode(r, buf);
        expect(out.has_value() && out->size() <= Record::max_encoded_size);
        expect(out->data() == buf.data()) << "the encoding is a prefix of the buffer";
    };
    "encoded_size gives the size or the error"_test = []
    {
        const Record r = full();
        nanopb::buffer_for<Record> buf{};
        auto out = nanopb::encode(r, buf);
        expect(*nanopb::encoded_size(r) == out->size());
        Record bad;
        for (char& c : std::span(bad.name.data(), 8))
        {
            c = 'x'; // no terminator
        }
        expect(!nanopb::encoded_size(bad).has_value()) << "instead of 0, as ByteSizeLong() gave";
    };
};

suite<"decode"> decode = []
{
    "a failure leaves the message empty"_test = []
    {
        // values with four items: one over the bound
        auto [ok, r] = decode_into_full("\x1a\x04\x01\x02\x03\x04"sv);
        expect(!ok);
        expect(npbm::equal(r, Record{}));
        expect(r.values.size() == 0_u) << "not one above the bound";
        expect(r.values.try_push_back(1) != nullptr) << "usable again";
    };
    "input over a bound rejects the whole message (nanopb)"_test = []
    {
        for (std::string_view wire : {"\x0a\x08"
                                      "12345678"sv,                     // name
                                      "\x12\x05\x01\x02\x03\x04\x05"sv, // blob
                                      "\x22\x00\x22\x00\x22\x00"sv,     // points
                                      "\x62\x08"
                                      "12345678"sv})
        { // text
            auto [ok, r] = decode_into_full(wire);
            expect(!ok && npbm::equal(r, Record{}));
        }
    };
    "a decoded message replaces the old content"_test = []
    {
        auto [ok, r] = decode_into_full("\x58\x05"sv); // number = 5
        expect(ok);
        expect(r.name.empty() && r.values.empty() && !r.offset && r.labels.empty());
        expect(r.choice.number() != nullptr && *r.choice.number() == 5_u);
    };
    "unknown fields are dropped (nanopb)"_test = []
    {
        Record r;
        // fields 15 and 127, which a newer revision may have, and number = 5
        expect(nanopb::decode(octets("\x78\x01\xf8\x07\x01\x58\x05"sv), r).has_value());
        nanopb::buffer_for<Record> buf{};
        auto out = nanopb::encode(r, buf);
        expect(out.has_value());
        const std::array<std::uint8_t, 2> number{0x58, 5};
        expect(std::search(out->begin(), out->end(), number.begin(), number.end()) != out->end());
        expect(out->size() == 13_u) << "number and the fixed fields only";
    };
};

suite<"messages"> messages = []
{
    "a message is an aggregate; T{} is the empty message"_test = []
    {
        static_assert(std::is_aggregate_v<Record>);
        static_assert(std::is_trivially_copyable_v<Record> && std::is_standard_layout_v<Record>);
        Record r;
        expect(npbm::equal(r, Record{})) << "members start empty";
        r = full();
        Record copy = r;
        expect(npbm::equal(copy, r));
        r = {};
        expect(npbm::equal(r, Record{}));
    };
    "field numbers and the maximum size are constants"_test = []
    {
        static_assert(Record::field_number::text == 12);
        static_assert(sizeof(nanopb::buffer_for<Record>) == Record::max_encoded_size);
    };
};

} // namespace

int main()
{
    return static_cast<int>(boost::ut::cfg<>.run());
}
