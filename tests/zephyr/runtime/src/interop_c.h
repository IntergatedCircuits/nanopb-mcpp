/* SPDX-License-Identifier: Zlib */
/** \file
 *  \brief Declare the nanopb C side of the interoperability tests.
 */
#ifndef INTEROP_C_H
#define INTEROP_C_H

#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>

#ifdef __cplusplus
extern "C"
{
#endif

    /** \brief Encode the reference record with nanopb C.
     *
     *  \return The number of octets written, 0 on failure.
     */
    size_t interop_c_encode(uint8_t* buffer, size_t size);

    /** \brief Decode a record with nanopb C and check that it is the reference record. */
    bool interop_c_check(const uint8_t* buffer, size_t size);

    /** \brief Return `sizeof` the C enum `interop_Kind`. */
    size_t interop_c_kind_size(void);

    /** \brief Return whether nanopb C decodes a `KindHolder` with this kind value. */
    bool interop_c_decode_kind(uint32_t value);

    /** \brief Return nanopb C's maximum encoded size of `interop.Record`. */
    size_t interop_c_record_max_size(void);

#ifdef __cplusplus
}
#endif

#endif /* INTEROP_C_H */
