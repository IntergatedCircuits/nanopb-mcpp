// SPDX-License-Identifier: Zlib
/** \file
 *  \brief Test the size of generated enums and what it means for decoding.
 *
 *  With `enum_size=int` every enum is 4 bytes and holds any value of a newer
 *  schema. With `enum_size=nanopb` an enum is as small as its values allow,
 *  or as wide as its `enum_intsize`, the size of nanopb's C enum with short
 *  enums; a value that does not fit makes the decoder reject the message.
 */
#include <array>
#include <cstddef>
#include <cstdint>
#include <span>

#include <zephyr/ztest.h>

#include "interop.pb.hpp"
#include "interop_c.h"
#include "ztest/v1/messages.pb.hpp"

namespace
{

/** \brief Return whether `ColorHolder` decodes a color of `value`. */
bool cpp_decodes_color(std::uint32_t value)
{
    const ztest::v1::AnyColor any{.color = value};
    nanopb::buffer_for<ztest::v1::AnyColor> buffer;
    auto encoded = nanopb::encode(any, buffer);
    zassert_true(encoded.has_value());
    ztest::v1::ColorHolder holder;
    return nanopb::decode(*encoded, holder).has_value() &&
           static_cast<std::uint32_t>(holder.color) == value;
}

/** \brief Return whether this target uses short enums for C (ARM EABI default). */
constexpr bool short_enums()
{
#if defined(__ARM_SIZEOF_MINIMAL_ENUM) && __ARM_SIZEOF_MINIMAL_ENUM == 1
    return true;
#else
    return false;
#endif
}

} // namespace

ZTEST(mcpp_enum_size, test_sizes)
{
    if (IS_ENABLED(CONFIG_NANOPB_MCPP_ENUM_SIZE_NANOPB))
    {
        zassert_equal(sizeof(ztest::v1::Color), 1U, "smallest base for 0..2");
        zassert_equal(sizeof(ztest::v1::Sparse), 2U, "smallest base for 0..1000");
        zassert_equal(sizeof(ztest::common::v1::Level), 2U, "enum_intsize IS_16");
        if (short_enums())
        {
            zassert_equal(sizeof(interop::Kind), interop_c_kind_size(),
                          "C and C++ enums agree with short enums");
        }
    }
    else
    {
        zassert_equal(sizeof(ztest::v1::Color), sizeof(int));
        zassert_equal(sizeof(ztest::v1::Sparse), sizeof(int));
        zassert_equal(sizeof(ztest::common::v1::Level), sizeof(int));
    }
}

ZTEST(mcpp_enum_size, test_unknown_value)
{
    zassert_true(cpp_decodes_color(2));
    zassert_true(cpp_decodes_color(200), "an unknown value that fits is kept");
    if (IS_ENABLED(CONFIG_NANOPB_MCPP_ENUM_SIZE_NANOPB))
    {
        zassert_false(cpp_decodes_color(300), "a 1-byte enum rejects 300");
    }
    else
    {
        zassert_true(cpp_decodes_color(300), "an int enum keeps 300");
    }
    // nanopb C on the same target: its enum size depends on short enums.
    zassert_equal(interop_c_decode_kind(300), interop_c_kind_size() >= 2);
}

ZTEST_SUITE(mcpp_enum_size, nullptr, nullptr, nullptr, nullptr, nullptr);
