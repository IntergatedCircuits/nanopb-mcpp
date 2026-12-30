/* SPDX-License-Identifier: Zlib */
/** \file
 *  \brief Declare the C module of the sample.
 */
#ifndef SENSOR_C_H
#define SENSOR_C_H

#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>

#ifdef __cplusplus
extern "C"
{
#endif

    /** \brief Encode a telemetry record with nanopb's C structures.
     *
     *  \return The number of octets written to `buffer`, 0 on failure.
     */
    size_t sensor_c_encode(uint8_t* buffer, size_t size);

    /** \brief Decode a record with nanopb's C structures and check its contents.
     *
     *  \return `true` if the record holds what the C++ module writes.
     */
    bool sensor_c_check(const uint8_t* buffer, size_t size);

#ifdef __cplusplus
}
#endif

#endif /* SENSOR_C_H */
