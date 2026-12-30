// SPDX-License-Identifier: Zlib
/** \file
 *  \brief Exchange messages of one schema between nanopb C and nanopb-mcpp.
 */
#include <array>
#include <cstddef>
#include <cstdint>
#include <span>

#include <zephyr/ztest.h>

#include "interop.pb.hpp"
#include "interop_c.h"

namespace
{

/** \brief Return the reference record that `interop_c.c` also builds. */
interop::Record reference()
{
    interop::Record r;
    r.id = 4242;
    r.kind = interop::Kind::B;
    r.name = "eleven char";
    r.blob = {1, 2, 3, 4, 5, 6};
    r.items = {{.value = -5, .label = "first"}, {.value = 1000}};
    r.ratio = 0.5F;
    r.kinds = {interop::Kind::A, interop::Kind::B, interop::Kind::UNSPECIFIED};
    r.labels = {{3, "three"}};
    interop::Item& item = r.payload.emplace_item();
    item.value = 7;
    item.label = "inner";
    return r;
}

} // namespace

ZTEST(mcpp_interop, test_max_size_matches_c)
{
    zassert_equal(interop::Record::max_encoded_size, interop_c_record_max_size());
}

ZTEST(mcpp_interop, test_c_to_cpp)
{
    nanopb::buffer_for<interop::Record> buffer;
    const std::size_t size = interop_c_encode(buffer.data(), buffer.size());
    zassert_not_equal(size, 0U);
    interop::Record got;
    zassert_true(nanopb::decode(std::span(buffer).first(size), got).has_value());
    zassert_true(got == reference());
    nanopb::buffer_for<interop::Record> again;
    auto encoded = nanopb::encode(got, again);
    zassert_true(encoded.has_value());
    zassert_equal(encoded->size(), size, "both encode the same octets");
    zassert_mem_equal(encoded->data(), buffer.data(), size);
}

ZTEST(mcpp_interop, test_cpp_to_c)
{
    const interop::Record r = reference();
    nanopb::buffer_for<interop::Record> buffer;
    auto encoded = nanopb::encode(r, buffer);
    zassert_true(encoded.has_value());
    zassert_true(interop_c_check(encoded->data(), encoded->size()));
}

ZTEST_SUITE(mcpp_interop, nullptr, nullptr, nullptr, nullptr, nullptr);
