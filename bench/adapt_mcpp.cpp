// SPDX-License-Identifier: Zlib
/** \file
 *  \brief Adapt nanopb-mcpp's output to the benchmark harness.
 *
 *  Encoding and decoding use `nanopb::encode()` and `nanopb::decode()` on a
 *  span, so that the instruction counts compare with one `pb_encode()` or
 *  `pb_decode()` call of nanopb C.
 */
#include <cstddef>
#include <cstdint>
#include <span>

#include BENCH_CPP_HEADER
#include "bench_list.h"

#define X(M)                                                                                       \
    static BENCH_CPP_TYPE(M) g_##M;                                                                \
    extern "C" const std::size_t size_##M = sizeof(g_##M);                                         \
    extern "C" int enc_##M(std::uint8_t* out, std::size_t cap)                                     \
    {                                                                                              \
        auto encoded = nanopb::encode(g_##M, std::span(out, cap));                                 \
        return encoded.has_value() ? static_cast<int>(encoded->size()) : -1;                       \
    }                                                                                              \
    extern "C" int dec_##M(const std::uint8_t* in, std::size_t len)                                \
    {                                                                                              \
        return nanopb::decode(std::span(in, len), g_##M).has_value() ? 0 : -1;                     \
    }
BENCH_MESSAGES(X)
