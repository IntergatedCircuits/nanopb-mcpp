// SPDX-License-Identifier: Zlib
//
// Build a reading, encode it, decode it again and print it. The documentation
// includes the parts between the [name] markers, so that its examples compile.
#include <cstddef>
#include <cstdint>
#include <cstdio>
#include <string_view>

#include "example/v1/sensor.pb.hpp"

namespace
{

void log(std::string_view text)
{
    std::printf("%.*s\n", static_cast<int>(text.size()), text.data());
}

int run(std::string_view input)
{
    // [build]
    using example::v1::Reading;

    Reading r{
        .kind = Reading::Kind::TEMPERATURE,
        .value = 21.5F,
        .unit = "degC", // a literal over 7 characters does not compile
    };
    if (!r.history.try_push_back(20))
    {
        // full
    }
    r.offset = -3;
    r.location.emplace() = {.x = 1, .y = 2};
    if (auto* v = r.labels.try_emplace("room"))
    {
        *v = 4;
    }
    else
    {
        // full, or the key is too long
    }
    r.source.emplace_sensor_id() = 17;
    if (!r.unit.try_assign(input))
    {
        // too long, or contains a NUL
    }
    // [build]

    // [encode]
    nanopb::buffer_for<Reading> buf;
    auto encoded = nanopb::encode(r, buf);
    if (!encoded)
    {
        log(encoded.error().message());
        return 1;
    }
    std::printf("%zu of at most %zu octets\n", encoded->size(), Reading::max_encoded_size);
    // [encode]

    // [decode]
    Reading d;
    if (auto st = nanopb::decode(*encoded, d); !st)
    {
        log(st.error().message()); // d is Reading{}
        return 2;
    }
    // [decode]

    // [read]
    std::string_view unit = d.unit;
    for (std::uint32_t h : d.history)
    {
        std::printf("history %u\n", static_cast<unsigned>(h));
    }
    if (const std::int32_t* room = d.labels.find("room"))
    {
        std::printf("room %d\n", static_cast<int>(*room));
    }
    switch (d.source.which())
    {
    case Reading::Source::Case::sensor_id:
        std::printf("sensor %u\n", static_cast<unsigned>(*d.source.sensor_id()));
        break;
    case Reading::Source::Case::remote:
        log(*d.source.remote());
        break;
    case Reading::Source::Case::none:
        break;
    }
    std::string_view kind = nanopb::enum_name(d.kind);
    // [read]
    std::printf("%.*s %.1f %.*s\n", static_cast<int>(kind.size()), kind.data(),
                static_cast<double>(d.value), static_cast<int>(unit.size()), unit.data());
    return d == r ? 0 : 3;
}

} // namespace

int main()
{
    return run("kPa");
}
