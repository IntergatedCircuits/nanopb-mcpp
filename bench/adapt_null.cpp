// SPDX-License-Identifier: Zlib
/** \file
 *  \brief Provide adapter stubs without a payload library.
 *
 *  The image built with these stubs holds the harness, the test vectors and
 *  the C library only. Its flash and RAM use are subtracted from the images
 *  of the libraries, so that their results hold the payload library alone.
 */
#include <cstddef>
#include <cstdint>

#include "bench_list.h"

#define X(M)                                                                                       \
    extern "C" const std::size_t size_##M = 0;                                                     \
    extern "C" int enc_##M(std::uint8_t*, std::size_t)                                             \
    {                                                                                              \
        return -1;                                                                                 \
    }                                                                                              \
    extern "C" int dec_##M(const std::uint8_t*, std::size_t)                                       \
    {                                                                                              \
        return -1;                                                                                 \
    }
BENCH_MESSAGES(X)
