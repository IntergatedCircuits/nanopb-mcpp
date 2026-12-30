// SPDX-License-Identifier: Zlib
/** \file
 *  \brief Exchange messages of one schema between nanopb C and nanopb-mcpp code.
 *
 *  This translation unit includes both nanopb's C header and nanopb_mcpp's
 *  header of the same schema; their names do not collide. The C and C++
 *  objects have different layouts and are exchanged by encoding them.
 */
#include <cstddef>
#include <cstdint>
#include <span>

#include <zephyr/sys/printk.h>

#include "mixed/v1/telemetry.pb.hpp"
#include "sensor_c.h"
#include "src/mixed/v1/telemetry.pb.h"

namespace
{

/** \brief Return whether `t` holds what the C module writes. */
bool from_c_ok(const mixed::v1::Telemetry& t)
{
    const float* reading = t.value.reading();
    return t.level == mixed::v1::Level::WARNING && t.source == "c-module" && t.track.size() == 2 &&
           t.track[0].x == 10 && t.track[0].y == -20 && t.track[1].x == 30 && t.track[1].y == -40 &&
           t.raw.size() == 3 && t.raw[0] == 0xde && reading != nullptr && *reading == 2.5F;
}

} // namespace

int main()
{
    // The same maximum size from both generators.
    static_assert(mixed::v1::Telemetry::max_encoded_size == mixed_v1_Telemetry_size);

    nanopb::buffer_for<mixed::v1::Telemetry> buffer;
    const std::size_t c_size = sensor_c_encode(buffer.data(), buffer.size());
    mixed::v1::Telemetry from_c;
    const bool c_to_cpp = c_size != 0 &&
                          nanopb::decode(std::span(buffer).first(c_size), from_c).has_value() &&
                          from_c_ok(from_c);
    printk("C -> C++: %s (%u octets)\n", c_to_cpp ? "ok" : "FAILED", static_cast<unsigned>(c_size));

    mixed::v1::Telemetry t{
        .level = mixed::v1::Level::INFO,
        .source = "cpp-module",
        .track = {{.x = -7, .y = 8}},
        .raw = {0x55, 0xaa},
    };
    t.value.emplace_note() = "from C++";
    auto encoded = nanopb::encode(t, buffer);
    const bool cpp_to_c = encoded.has_value() && sensor_c_check(encoded->data(), encoded->size());
    printk("C++ -> C: %s (%u octets)\n", cpp_to_c ? "ok" : "FAILED",
           static_cast<unsigned>(encoded.has_value() ? encoded->size() : 0));

    printk("sizeof C %u, C++ %u\n", static_cast<unsigned>(sizeof(mixed_v1_Telemetry)),
           static_cast<unsigned>(sizeof(mixed::v1::Telemetry)));
    printk(c_to_cpp && cpp_to_c ? "PASS\n" : "FAIL\n");
    return 0;
}
