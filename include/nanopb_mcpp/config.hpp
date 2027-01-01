// SPDX-License-Identifier: Zlib
/** \file
 *  \brief Define the version and the nanopb configuration checks of the runtime.
 *
 *  The runtime and all generated sources of a program must use the same nanopb
 *  configuration (`PB_FIELD_32BIT`, `PB_NO_ERRMSG`, `PB_BUFFER_ONLY`,
 *  `PB_WITHOUT_64BIT`, `PB_CONVERT_DOUBLE_FLOAT`), and so must nanopb's core
 *  library. The CMake build defines `NANOPB_MCPP_EXPECTED_CFG` for every
 *  user of the runtime, and for a check source in the core library, so a
 *  source compiled with another configuration fails to compile. Without it,
 *  the configuration is still encoded in `NANOPB_MCPP_ABI`, which names the
 *  namespace of the runtime's functions and the descriptor of every
 *  generated message, so a mismatch fails at link time with an undefined
 *  symbol that names both configurations.
 */
#ifndef NANOPB_MCPP_CONFIG_HPP
#define NANOPB_MCPP_CONFIG_HPP

#ifdef NANOPB_MCPP_CONFIG_HEADER
// A header of the user or the build, included first by every source that
// uses the runtime, for example to define NANOPB_MCPP_ASSERT.
#include NANOPB_MCPP_CONFIG_HEADER
#endif

#include <pb.h>

// Macros, not an enum, so that #if can compare them.
// NOLINTBEGIN(cppcoreguidelines-macro-to-enum,modernize-macro-to-enum)
/** \brief Major version of the runtime. */
#define NANOPB_MCPP_VERSION_MAJOR 0
/** \brief Minor version of the runtime. */
#define NANOPB_MCPP_VERSION_MINOR 1
/** \brief Patch version of the runtime. */
#define NANOPB_MCPP_VERSION_PATCH 0
// NOLINTEND(cppcoreguidelines-macro-to-enum,modernize-macro-to-enum)
/** \brief Version of the runtime as a string. */
#define NANOPB_MCPP_VERSION_STRING "0.1.0rc1"

#if !defined(PB_PROTO_HEADER_VERSION) || PB_PROTO_HEADER_VERSION != 40
#error "nanopb_mcpp needs a pb.h with PB_PROTO_HEADER_VERSION 40 (nanopb 0.4.8 to 1.0)"
#endif

#if __cplusplus < 202002L && !(defined(_MSVC_LANG) && _MSVC_LANG >= 202002L)
#error "nanopb_mcpp needs C++20 or newer"
#endif

#ifdef PB_FIELD_32BIT
#define NANOPB_MCPP_CFG_F 1
#else
#define NANOPB_MCPP_CFG_F 0
#endif
#ifdef PB_NO_ERRMSG
#define NANOPB_MCPP_CFG_E 1
#else
#define NANOPB_MCPP_CFG_E 0
#endif
#ifdef PB_BUFFER_ONLY
#define NANOPB_MCPP_CFG_B 1
#else
#define NANOPB_MCPP_CFG_B 0
#endif
#ifdef PB_WITHOUT_64BIT
#define NANOPB_MCPP_CFG_W 1
#else
#define NANOPB_MCPP_CFG_W 0
#endif
#ifdef PB_CONVERT_DOUBLE_FLOAT
#define NANOPB_MCPP_CFG_D 1
#else
#define NANOPB_MCPP_CFG_D 0
#endif

/** \brief Encode the nanopb configuration as a number, one bit per macro.
 *
 *  Bit 0 to 4 tell whether `PB_FIELD_32BIT`, `PB_NO_ERRMSG`,
 *  `PB_BUFFER_ONLY`, `PB_WITHOUT_64BIT` and `PB_CONVERT_DOUBLE_FLOAT` are
 *  defined. `src/nanopb_core_check.c` computes the same number.
 */
#define NANOPB_MCPP_CFG_BITS                                                                       \
    (NANOPB_MCPP_CFG_F | (NANOPB_MCPP_CFG_E << 1) | (NANOPB_MCPP_CFG_B << 2) |                     \
     (NANOPB_MCPP_CFG_W << 3) | (NANOPB_MCPP_CFG_D << 4))

#if defined(NANOPB_MCPP_EXPECTED_CFG) && NANOPB_MCPP_EXPECTED_CFG != NANOPB_MCPP_CFG_BITS
#error                                                                                             \
    "nanopb_mcpp: this source has another nanopb configuration (PB_FIELD_32BIT, PB_NO_ERRMSG, PB_BUFFER_ONLY, PB_WITHOUT_64BIT, PB_CONVERT_DOUBLE_FLOAT) than the runtime; set it with the NANOPB_MCPP_* CMake options, not on single targets"
#endif

#define NANOPB_MCPP_CAT_X(a, b) a##b
#define NANOPB_MCPP_CAT(a, b) NANOPB_MCPP_CAT_X(a, b)
#define NANOPB_MCPP_ABI_NAME(f, e, b, w, d) cfg_f##f##_e##e##_b##b##_w##w##_d##d
#define NANOPB_MCPP_ABI_X(f, e, b, w, d) NANOPB_MCPP_ABI_NAME(f, e, b, w, d)

/** \brief Name the nanopb configuration, as `cfg_f0_e0_b0_w0_d0`.
 *
 *  Each digit tells whether `PB_FIELD_32BIT`, `PB_NO_ERRMSG`,
 *  `PB_BUFFER_ONLY`, `PB_WITHOUT_64BIT` and `PB_CONVERT_DOUBLE_FLOAT` are
 *  defined.
 */
#define NANOPB_MCPP_ABI                                                                            \
    NANOPB_MCPP_ABI_X(NANOPB_MCPP_CFG_F, NANOPB_MCPP_CFG_E, NANOPB_MCPP_CFG_B, NANOPB_MCPP_CFG_W,  \
                      NANOPB_MCPP_CFG_D)

/** \brief Name the descriptor member of generated messages for this configuration. */
#define NANOPB_MCPP_DESCRIPTOR NANOPB_MCPP_CAT(npb_desc_, NANOPB_MCPP_ABI)

#if defined(__GNUC__) || defined(__clang__)
/** \brief Start a region in which uses of deprecated entities do not warn. */
#define NANOPB_MCPP_SUPPRESS_DEPRECATED_BEGIN                                                      \
    _Pragma("GCC diagnostic push") _Pragma("GCC diagnostic ignored \"-Wdeprecated-declarations\"")
/** \brief End a region started by `NANOPB_MCPP_SUPPRESS_DEPRECATED_BEGIN`. */
#define NANOPB_MCPP_SUPPRESS_DEPRECATED_END _Pragma("GCC diagnostic pop")
#elif defined(_MSC_VER)
#define NANOPB_MCPP_SUPPRESS_DEPRECATED_BEGIN                                                      \
    __pragma(warning(push)) __pragma(warning(disable : 4996))
#define NANOPB_MCPP_SUPPRESS_DEPRECATED_END __pragma(warning(pop))
#else
#define NANOPB_MCPP_SUPPRESS_DEPRECATED_BEGIN
#define NANOPB_MCPP_SUPPRESS_DEPRECATED_END
#endif

#if !defined(NANOPB_MCPP_ASSERT) && defined(__ZEPHYR__)
#include <zephyr/sys/__assert.h>
#define NANOPB_MCPP_ASSERT(cond) __ASSERT_NO_MSG(cond)
#endif
#ifndef NANOPB_MCPP_ASSERT
/** \brief Check a precondition of an unchecked operation.
 *
 *  `operator[]`, `front()`, `back()` and `pop_back()` of
 *  `nanopb::inplace_vector`, `*` and `->` of an empty `nanopb::optional`,
 *  `erase()` with an iterator outside the container, and the value of a
 *  `nanopb::result` without one call it with the condition that must hold.
 *  It expands to nothing by default. To trap or log a violation in debug
 *  builds, define it on the command line, or in a header named by
 *  `NANOPB_MCPP_CONFIG_HEADER` (for example `-DNANOPB_MCPP_CONFIG_HEADER=<my_assert.h>`),
 *  which every source that uses the runtime includes first, generated sources
 *  too. Use the same definition in every source of a program. The Zephyr
 *  module maps it to `__ASSERT_NO_MSG`.
 *  The operations stay memory-safe where they can when the check is off:
 *  `pop_back()` on an empty container does nothing.
 */
#define NANOPB_MCPP_ASSERT(cond) static_cast<void>(0)
#endif

#ifdef __clang__
/** \brief Mark a parameter or `this` whose lifetime bounds the returned view. */
#define NANOPB_MCPP_LIFETIMEBOUND [[clang::lifetimebound]]
#elif defined(_MSC_VER) && _MSC_VER >= 1937
#define NANOPB_MCPP_LIFETIMEBOUND [[msvc::lifetimebound]]
#else
#define NANOPB_MCPP_LIFETIMEBOUND
#endif

#if defined(_MSC_VER) && !defined(__clang__)
/** \brief Make a constructor from constants `consteval`; with MSVC, `constexpr`.
 *
 *  MSVC 19.44 rejects a `consteval` constructor of a member in the
 *  initializer of a local aggregate (C7595), which is how messages are
 *  initialized. The checks of these constructors then fail the build in a
 *  constant expression, and abort the program elsewhere.
 */
#define NANOPB_MCPP_CONSTEVAL constexpr
#else
/** \brief Make a constructor from constants `consteval`; with MSVC, `constexpr`. */
#define NANOPB_MCPP_CONSTEVAL consteval
#endif

namespace nanopb::inline mcpp_v1::mcpp_detail
{

/** \brief Check that generated code of version `GEN_MAJOR.GEN_MINOR` fits this runtime.
 *
 *  Before 1.0 the minor versions must be equal; from 1.0 the major versions
 *  must be equal and the runtime must be at least as new. A failure names
 *  the runtime version in its message and the generator version in the
 *  template arguments.
 */
template <int GEN_MAJOR, int GEN_MINOR>
struct GeneratedCodeVersion
{
    static constexpr int runtime_major = NANOPB_MCPP_VERSION_MAJOR;
    static constexpr int runtime_minor = NANOPB_MCPP_VERSION_MINOR;
    static constexpr bool compatible =
        GEN_MAJOR == runtime_major &&
        (runtime_major == 0 ? GEN_MINOR == runtime_minor : GEN_MINOR <= runtime_minor);
    static_assert(compatible, "nanopb-mcpp runtime " NANOPB_MCPP_VERSION_STRING
                              " cannot use code of the generator version in the template "
                              "arguments <major, minor>");
};

} // namespace nanopb::inline mcpp_v1::mcpp_detail

#endif // NANOPB_MCPP_CONFIG_HPP
