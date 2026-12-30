// SPDX-License-Identifier: Zlib
/** \file
 *  \brief Encode a message with nanopb-mcpp, decode it again and print it.
 */
#include <cstddef>
#include <cstdint>
#include <string_view>

#include <zephyr/sys/printk.h>

#include "sample/v1/status.pb.hpp"

using sample::v1::Status;

namespace
{

/** \brief Print the fields of `status` on one line. */
void print_status(const char* what, const Status& status)
{
    const std::string_view mode = nanopb::enum_name(status.mode);
    const std::string_view name = status.name;
    printk("%s: mode=%.*s name=%.*s temperatures=", what, static_cast<int>(mode.size()),
           mode.data(), static_cast<int>(name.size()), name.data());
    for (std::int32_t t : status.temperatures)
    {
        printk("%d,", static_cast<int>(t));
    }
    if (status.uptime_s)
    {
        printk(" uptime=%u", static_cast<unsigned>(*status.uptime_s));
    }
    else
    {
        printk(" uptime=unset");
    }
    if (const auto* message = status.detail.message())
    {
        printk(" message=%s\n", message->c_str());
    }
    else if (const auto* code = status.detail.error_code())
    {
        printk(" error_code=%u\n", static_cast<unsigned>(*code));
    }
    else
    {
        printk("\n");
    }
}

} // namespace

int main()
{
    // A literal longer than the bound of a string would not compile.
    Status status{
        .mode = Status::Mode::RUNNING,
        .name = "pump-3",
        .temperatures = {21, -4},
        .uptime_s = 3600,
    };
    status.detail.emplace_message() = "all good";
    print_status("original", status);

    // A run-time value is checked: try_assign() refuses it and keeps the value.
    const std::string_view input = "a name longer than fifteen characters";
    const bool accepted = status.name.try_assign(input);
    printk("set_name too long: %s, name still %s\n", accepted ? "accepted" : "refused",
           status.name.c_str());

    nanopb::buffer_for<Status> buffer;
    auto encoded = nanopb::encode(status, buffer);
    if (!encoded)
    {
        printk("encoding failed: %s\n", encoded.error().c_str());
        return 1;
    }
    printk("encoded %u of at most %u octets:", static_cast<unsigned>(encoded->size()),
           static_cast<unsigned>(Status::max_encoded_size));
    for (std::uint8_t octet : *encoded)
    {
        printk(" %02x", octet);
    }
    printk("\n");

    Status decoded;
    if (auto st = nanopb::decode(*encoded, decoded); !st)
    {
        printk("decoding failed: %s\n", st.error().c_str());
        return 1;
    }
    print_status("decoded", decoded);
    printk("done\n");
    return 0;
}
