// SPDX-License-Identifier: Zlib
//
// Testee for protobuf's conformance_test_runner.
//
// The runner writes requests to stdin and reads responses from stdout, each
// as a 32-bit little-endian length followed by a serialized
// conformance.ConformanceRequest or ConformanceResponse. The testee handles
// the proto3 binary tests: it decodes the payload into TestAllTypesProto3 and
// encodes it again. JSON, text format, proto2 and editions messages are
// answered with "skipped".
#include <cstddef>
#include <cstdint>
#include <cstdio>
#include <span>
#include <string_view>

#include "conformance/conformance.pb.hpp"
#include "google/protobuf/test_messages_proto3.pb.hpp"

namespace
{

constexpr std::string_view kTestMessage = "protobuf_test_messages.proto3.TestAllTypesProto3";
constexpr std::string_view kFailureSet = "conformance.FailureSet";

// Messages and buffers are static: they are far too large for the stack.
conformance::ConformanceRequest request;
conformance::ConformanceResponse response;
protobuf_test_messages::proto3::TestAllTypesProto3 message;
std::uint8_t input[1U << 20];
std::uint8_t output[1U << 20];

bool read_exact(void* data, std::size_t size)
{
    return std::fread(data, 1, size, stdin) == size;
}

bool write_exact(const void* data, std::size_t size)
{
    return std::fwrite(data, 1, size, stdout) == size;
}

std::uint32_t load_le32(const std::uint8_t* p)
{
    return static_cast<std::uint32_t>(p[0]) | (static_cast<std::uint32_t>(p[1]) << 8) |
           (static_cast<std::uint32_t>(p[2]) << 16) | (static_cast<std::uint32_t>(p[3]) << 24);
}

void store_le32(std::uint8_t* p, std::uint32_t v)
{
    for (int i = 0; i < 4; ++i)
    {
        p[i] = static_cast<std::uint8_t>(v >> (8 * i));
    }
}

/** \brief Set `out` to `text`, cut to the bound of `out`; the runner shows it to a person. */
template <std::size_t N>
void set_text(nanopb::inplace_string<N>& out, std::string_view text)
{
    static_cast<void>(out.try_assign(text.substr(0, N)));
}

void handle(std::size_t size, bool fits)
{
    response = {};
    if (!fits || !nanopb::decode(std::span(input, size), request))
    {
        set_text(response.result.emplace_skipped(), "request exceeds the bounds of the testee");
        return;
    }
    if (request.message_type == kFailureSet)
    {
        // An empty FailureSet: the runner uses the --failure_list file instead.
        response.result.emplace_protobuf_payload();
        return;
    }
    const auto* payload = request.payload.protobuf_payload();
    if (payload == nullptr || request.requested_output_format != conformance::WireFormat::PROTOBUF)
    {
        set_text(response.result.emplace_skipped(), "only the binary wire format is supported");
        return;
    }
    if (request.message_type != kTestMessage)
    {
        set_text(response.result.emplace_skipped(), "only proto3 TestAllTypesProto3 is supported");
        return;
    }
    if (auto st = nanopb::decode(*payload, message); !st)
    {
        set_text(response.result.emplace_parse_error(), st.error().message());
        return;
    }
    auto encoded = nanopb::encode(message, output);
    if (!encoded)
    {
        set_text(response.result.emplace_serialize_error(), encoded.error().message());
        return;
    }
    if (!response.result.emplace_protobuf_payload().try_assign_range(*encoded))
    {
        set_text(response.result.emplace_runtime_error(),
                 "encoded message exceeds the response bound");
    }
}

} // namespace

int main()
{
    for (;;)
    {
        std::uint8_t header[4];
        if (!read_exact(header, sizeof(header)))
        {
            return 0; // the runner closed the pipe
        }
        const std::uint32_t size = load_le32(header);
        const bool fits = size <= sizeof(input);
        for (std::uint32_t done = 0; done < size;)
        {
            const std::size_t chunk =
                fits ? size : (size - done < sizeof(input) ? size - done : sizeof(input));
            if (!read_exact(input, chunk))
            {
                return 1;
            }
            done += static_cast<std::uint32_t>(chunk);
        }
        handle(size, fits);
        auto encoded = nanopb::encode(response, std::span(output).subspan(4));
        if (!encoded)
        {
            return 2;
        }
        const std::size_t written = encoded->size();
        store_le32(output, static_cast<std::uint32_t>(written));
        if (!write_exact(output, written + 4) || std::fflush(stdout) != 0)
        {
            return 3;
        }
    }
}
