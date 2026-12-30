// SPDX-License-Identifier: Zlib
/** \file
 *  \brief Check that nanopb's core library has the runtime's nanopb configuration.
 *
 *  CMake adds this file to nanopb's core library when that library is a
 *  target of the same build, and defines `NANOPB_MCPP_EXPECTED_CFG` for it
 *  as for the runtime. The core library then fails to compile when its
 *  configuration differs. The number is computed as `NANOPB_MCPP_CFG_BITS`
 *  in `include/nanopb_mcpp/config.hpp`.
 */
#include <pb.h>

#ifdef PB_FIELD_32BIT
#define NANOPB_MCPP_CORE_F 1
#else
#define NANOPB_MCPP_CORE_F 0
#endif
#ifdef PB_NO_ERRMSG
#define NANOPB_MCPP_CORE_E 1
#else
#define NANOPB_MCPP_CORE_E 0
#endif
#ifdef PB_BUFFER_ONLY
#define NANOPB_MCPP_CORE_B 1
#else
#define NANOPB_MCPP_CORE_B 0
#endif
#ifdef PB_WITHOUT_64BIT
#define NANOPB_MCPP_CORE_W 1
#else
#define NANOPB_MCPP_CORE_W 0
#endif
#ifdef PB_CONVERT_DOUBLE_FLOAT
#define NANOPB_MCPP_CORE_D 1
#else
#define NANOPB_MCPP_CORE_D 0
#endif

#define NANOPB_MCPP_CORE_CFG                                                                       \
	(NANOPB_MCPP_CORE_F | (NANOPB_MCPP_CORE_E << 1) | (NANOPB_MCPP_CORE_B << 2) |              \
	 (NANOPB_MCPP_CORE_W << 3) | (NANOPB_MCPP_CORE_D << 4))

#if !defined(NANOPB_MCPP_EXPECTED_CFG)
#error "nanopb_mcpp: NANOPB_MCPP_EXPECTED_CFG is not defined for the core library check"
#elif NANOPB_MCPP_CORE_CFG != NANOPB_MCPP_EXPECTED_CFG
#error "nanopb_mcpp: nanopb's core library has another nanopb configuration (PB_FIELD_32BIT, PB_NO_ERRMSG, PB_BUFFER_ONLY, PB_WITHOUT_64BIT, PB_CONVERT_DOUBLE_FLOAT) than the runtime; build both with the same macros"
#endif

/* ISO C needs at least one declaration in a translation unit. */
typedef int nanopb_mcpp_core_check;
