// SPDX-License-Identifier: Zlib
/** \file
 *  \brief Test encoding, decoding and the generated API on the target.
 */
#include <array>
#include <cstddef>
#include <cstdint>
#include <span>
#include <string_view>
#include <type_traits>

#include <pb_decode.h>
#include <pb_encode.h>
#include <zephyr/ztest.h>

#include "ztest/v1/messages.pb.hpp"
#ifdef ZTEST_HAVE_WIDE
#include "ztest/wide/v1/wide.pb.hpp"
#endif

using ztest::v1::All;
using ztest::v1::Inner;
using ztest::v1::Loose;

namespace
{

/** \brief Return `s` as octets. */
std::span<const std::uint8_t> octets(std::string_view s)
{
    return {reinterpret_cast<const std::uint8_t*>(s.data()), s.size()};
}

/** \brief Fill every field of `m` with values within the bounds.
 *
 *  Members are assigned one by one, as the suite also runs with
 *  `order=aligned`, where designated initializers follow the generated order.
 */
void fill(All& m)
{
    m = {};
    m.i32 = -123456;
    m.u32 = 4000000000U;
    m.s32 = -77;
    m.f32 = 0xdeadbeefU;
    m.sf32 = -5;
    m.flag = true;
    m.fl = 1.5F;
    m.text = "fifteen chars..";
    m.data = {0, 1, 2};
    m.color = ztest::v1::Color::GREEN;
    m.sparse = ztest::v1::Sparse::BIG;
    Inner& inner = m.inner.emplace();
    inner.a = 9;
    inner.tag = "in";
    auto& header = m.header.emplace();
    header.sequence = 77;
    header.level = ztest::common::v1::Level::HIGH;
    header.origin = "here";
    m.opt = 0;
    m.numbers = {1, 300, 70000};
    m.names = {"one", "two"};
    zassert_not_null(m.inners.try_emplace_back());
    m.inners[0].a = -1;
    m.colors = {ztest::v1::Color::RED};
    m.counters = {{"a", 1}, {"bb", 2}};
    zassert_true(m.choice.emplace_note().try_assign("a note"));
}

/** \brief Check that `m` holds what `fill()` sets. */
void check(const All& m)
{
    All want;
    fill(want);
    zassert_true(m == want);
    zassert_equal(m.u32, 4000000000U);
    zassert_true(m.text == "fifteen chars..");
    zassert_true(m.opt.has_value(), "explicit presence keeps a zero value");
    zassert_equal(m.numbers[2], 70000U);
    zassert_true(m.names[1] == "two");
    zassert_equal(m.choice.which(), All::Choice::Case::note);
    zassert_equal(*m.counters.find("bb"), 2U);
}

} // namespace

ZTEST(mcpp_runtime, test_round_trip)
{
    All m;
    fill(m);
    nanopb::buffer_for<All> buffer;
    auto encoded = nanopb::encode(m, buffer);
    zassert_true(encoded.has_value());
    zassert_equal(encoded->size(), nanopb::encoded_size(m).value_or(0));
    zassert_true(encoded->size() <= All::max_encoded_size);
    All decoded;
    decoded.u32 = 5; // decoding replaces the content
    zassert_true(nanopb::decode(*encoded, decoded).has_value());
    check(decoded);
}

ZTEST(mcpp_runtime, test_buffer_too_small)
{
    All m;
    fill(m);
    std::array<std::uint8_t, 8> buffer;
    auto encoded = nanopb::encode(m, buffer);
    zassert_false(encoded.has_value());
    zassert_false(encoded.error().message().empty());
}

ZTEST(mcpp_runtime, test_bounds)
{
    All m;
    zassert_true(m.text.try_assign("fifteen chars.."));
    zassert_false(m.text.try_assign("sixteen chars..."));
    zassert_true(m.text == "fifteen chars..", "a refused value leaves the field unchanged");
    zassert_false(m.data.try_assign_range(octets("123456789")));
    zassert_true(m.data.empty());
    for (std::uint32_t i = 0; i < 4; ++i)
    {
        zassert_not_null(m.numbers.try_push_back(i));
    }
    zassert_is_null(m.numbers.try_push_back(4), "a full repeated field refuses");
    zassert_equal(m.numbers.size(), 4U);
    zassert_not_null(m.names.try_emplace_back());
    zassert_false(m.names[0].try_assign("eight ch"), "an item longer than its bound is refused");
    zassert_not_null(m.inners.try_emplace_back());
    zassert_not_null(m.inners.try_emplace_back());
    zassert_is_null(m.inners.try_emplace_back());
    for (std::string_view key : {"a", "b", "c"})
    {
        zassert_true(m.counters.try_insert_or_assign(key, 1U));
    }
    zassert_false(m.counters.try_insert_or_assign("d", 1U), "a full map refuses");
    zassert_is_null(m.counters.try_emplace("too long key"));
}

ZTEST(mcpp_runtime, test_decode_over_bound)
{
    nanopb::buffer_for<Loose> buffer;
    All m;
    Loose loose;
    loose.text = "sixteen chars...";
    auto encoded = nanopb::encode(loose, buffer);
    zassert_true(encoded.has_value());
    auto st = nanopb::decode(*encoded, m);
    zassert_false(st.has_value(), "string over its bound");
    zassert_false(st.error().message().empty());

    loose = {};
    loose.data = {1, 2, 3, 4, 5, 6, 7, 8, 9};
    encoded = nanopb::encode(loose, buffer);
    zassert_false(nanopb::decode(*encoded, m).has_value(), "bytes over their bound");

    loose = {};
    loose.numbers = {0, 1, 2, 3, 4};
    encoded = nanopb::encode(loose, buffer);
    m.u32 = 1;
    zassert_false(nanopb::decode(*encoded, m).has_value(), "repeated field over its bound");
    zassert_true(m == All{}, "a failed decode leaves an empty message");
    zassert_equal(m.numbers.size(), 0U);

    loose.text = "fifteen chars..";
    loose.numbers = {0, 1, 2, 3};
    encoded = nanopb::encode(loose, buffer);
    zassert_true(nanopb::decode(*encoded, m).has_value(), "full fields at their bound decode");
    zassert_equal(m.numbers.size(), 4U);

    const std::uint8_t garbage[] = {0x0a, 0x7f};
    zassert_false(nanopb::decode(garbage, m).has_value());
}

ZTEST(mcpp_runtime, test_oneof)
{
    All m;
    zassert_equal(m.choice.which(), All::Choice::Case::none);
    zassert_is_null(m.choice.detail());
    m.choice.emplace_code() = 5;
    zassert_equal(m.choice.which(), All::Choice::Case::code);
    m.choice.emplace_detail().a = 3;
    zassert_equal(m.choice.which(), All::Choice::Case::detail);
    zassert_is_null(m.choice.code());
    zassert_equal(m.choice.detail()->a, 3);
    m.choice.reset();
    zassert_equal(m.choice.which(), All::Choice::Case::none);
}

ZTEST(mcpp_runtime, test_presence_and_copies)
{
    All m;
    zassert_false(m.opt.has_value());
    zassert_false(m.inner.has_value());
    m.opt = 0;
    zassert_true(m.opt.has_value());
    m.opt.reset();
    zassert_false(m.opt.has_value());
    fill(m);
    All copy = m;
    check(copy);
    All other;
    std::swap(other, copy);
    check(other);
    zassert_equal(copy.numbers.size(), 0U);
    other = {};
    zassert_equal(nanopb::encoded_size(other).value_or(1), 0U);
}

ZTEST(mcpp_runtime, test_map)
{
    All m;
    zassert_true(m.counters.try_insert_or_assign("x", 7U));
    zassert_true(m.counters.contains("x"));
    zassert_equal(*m.counters.find("x"), 7U);
    zassert_is_null(m.counters.find("missing"));
    std::uint32_t* v = m.counters.try_emplace("x");
    zassert_not_null(v);
    zassert_equal(*v, 7U, "a present value is kept");
    zassert_equal(m.counters.erase("x"), 1U);
    zassert_true(m.counters.empty());
    // counters: {"k": 1}, {"k": 2} on the wire
    const std::uint8_t wire[] = {0xba, 0x01, 0x05, 0x0a, 0x01, 'k', 0x10, 0x01,
                                 0xba, 0x01, 0x05, 0x0a, 0x01, 'k', 0x10, 0x02};
    zassert_true(nanopb::decode(wire, m).has_value());
    zassert_equal(m.counters.size(), 1U, "one entry per key");
    zassert_equal(*m.counters.find("k"), 2U, "the last value wins");
}

ZTEST(mcpp_runtime, test_enum_helpers)
{
    using ztest::v1::Color;
    using ztest::v1::Sparse;
    zassert_true(nanopb::enum_is_defined(Color::GREEN));
    zassert_false(nanopb::enum_is_defined(static_cast<Color>(3)));
    zassert_true(nanopb::enum_is_defined(Sparse::BIG));
    zassert_false(nanopb::enum_is_defined(static_cast<Sparse>(5)));
    zassert_equal(nanopb::enum_values<Color>.size(), 3U);
    zassert_true(nanopb::enum_name(Color::RED) == "COLOR_RED");
    zassert_true(nanopb::enum_name(static_cast<Color>(9)).empty());
    zassert_equal(nanopb::enum_cast<Color>("COLOR_GREEN").value_or(Color::UNSPECIFIED),
                  Color::GREEN);
    zassert_false(nanopb::enum_cast<Color>("GREEN").has_value());
}

ZTEST(mcpp_runtime, test_streams)
{
    All m;
    fill(m);
    nanopb::buffer_for<All> buffer;
    pb_ostream_t out = pb_ostream_from_buffer(buffer.data(), buffer.size());
    zassert_true(nanopb::encode(m, out).has_value());
    pb_istream_t in = pb_istream_from_buffer(buffer.data(), out.bytes_written);
    All decoded;
    zassert_true(nanopb::decode(in, decoded).has_value());
    check(decoded);
}

ZTEST(mcpp_runtime, test_wide)
{
#ifdef ZTEST_HAVE_WIDE
    using ztest::wide::v1::Wide;
    Wide w;
    w.i64 = -(INT64_C(1) << 40);
    w.u64 = UINT64_MAX;
    w.s64 = INT64_MIN;
    w.f64 = UINT64_C(0x0123456789abcdef);
    w.sf64 = -2;
    w.db = 0.25;
    w.values = {-3};
    nanopb::buffer_for<Wide> buffer;
    auto encoded = nanopb::encode(w, buffer);
    zassert_true(encoded.has_value());
    Wide d;
    zassert_true(nanopb::decode(*encoded, d).has_value());
    zassert_true(d == w);
    zassert_equal(d.s64, INT64_MIN);
#else
    ztest_test_skip();
#endif
}

ZTEST(mcpp_runtime, test_constinit_and_layout)
{
    static constinit All global; // constant-initialized, no static constructor
    zassert_equal(nanopb::encoded_size(global).value_or(1), 0U);
    static_assert(std::is_standard_layout_v<All> && std::is_trivially_copyable_v<All>);
    static_assert(std::is_aggregate_v<All>);
}

ZTEST_SUITE(mcpp_runtime, nullptr, nullptr, nullptr, nullptr, nullptr);
