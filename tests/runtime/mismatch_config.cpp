// SPDX-License-Identifier: Zlib
/** \file
 *  \brief Use generated code with PB_FIELD_32BIT against a runtime built without it.
 *
 *  This program must fail to compile: the runtime's headers check the nanopb
 *  configuration against `NANOPB_MCPP_EXPECTED_CFG`.
 */
#include "fx/text/v1/text.pb.hpp"

int main()
{
    const fx::text::v1::Text t{};
    nanopb::buffer_for<fx::text::v1::Text> buf{};
    return nanopb::encode(t, buf).has_value() ? 0 : 1;
}
