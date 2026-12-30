// SPDX-License-Identifier: Zlib
/** \file
 *  \brief Pack a field larger than 65535 octets without PB_FIELD_32BIT.
 *
 *  This program must fail to compile: nanopb reads the data size and the
 *  array size into the 16-bit `pb_size_t`, so `width()` rejects the field.
 */
#include <nanopb_mcpp/descriptor.hpp>

namespace d = nanopb::mcpp_detail;

constexpr d::FieldDesc blob{1, PB_ATYPE_STATIC | PB_HTYPE_SINGULAR | PB_LTYPE_STRING, 0, 0, 70000,
                            1};
static_assert(d::width(blob) == 8);
