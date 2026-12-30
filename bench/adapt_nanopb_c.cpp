// SPDX-License-Identifier: Zlib
/** \file
 *  \brief Adapt nanopb's C output to the benchmark harness: the reference.
 */
#include <cstddef>
#include <cstdint>

#include <pb_decode.h>
#include <pb_encode.h>

#include BENCH_C_HEADER
#include "bench_list.h"

#define X(M)                                                                                       \
    static BENCH_C_TYPE(M) g_##M;                                                                  \
    extern "C" const std::size_t size_##M = sizeof(g_##M);                                         \
    extern "C" int enc_##M(std::uint8_t* out, std::size_t cap)                                     \
    {                                                                                              \
        pb_ostream_t s = pb_ostream_from_buffer(out, cap);                                         \
        return pb_encode(&s, BENCH_C_FIELDS(M), &g_##M) ? static_cast<int>(s.bytes_written) : -1;  \
    }                                                                                              \
    extern "C" int dec_##M(const std::uint8_t* in, std::size_t len)                                \
    {                                                                                              \
        pb_istream_t s = pb_istream_from_buffer(in, len);                                          \
        return pb_decode(&s, BENCH_C_FIELDS(M), &g_##M) ? 0 : -1;                                  \
    }
BENCH_MESSAGES(X)
