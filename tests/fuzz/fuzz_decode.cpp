// SPDX-License-Identifier: Zlib
/** \file
 *  \brief Decode arbitrary input into one fixture message and check the round trip.
 *
 *  `FUZZ_HEADER` names the generated header and `FUZZ_TYPE` the message
 *  type. Input that decodes must encode again, and that encoding must decode
 *  and encode to the same octets.
 */
#include <array>
#include <cstddef>
#include <cstdint>
#include <cstring>
#include <span>

#include FUZZ_HEADER

namespace
{

using Message = FUZZ_TYPE;

// Enum fields may hold values the schema does not define, which can take more
// octets than the defined values max_encoded_size counts.
constexpr std::size_t kBuffer = 2 * Message::max_encoded_size + 64;

Message g_first;
Message g_second;
std::array<std::uint8_t, kBuffer> g_one;
std::array<std::uint8_t, kBuffer> g_two;

} // namespace

extern "C" int LLVMFuzzerTestOneInput(const std::uint8_t* data, std::size_t size)
{
    if (!nanopb::decode(std::span(data, size), g_first))
    {
        // a failed decode leaves an empty message
        if (!(g_first == Message{}))
        {
            __builtin_trap();
        }
        return 0;
    }
    auto one = nanopb::encode(g_first, g_one);
    auto size_one = nanopb::encoded_size(g_first);
    if (!one || !size_one || *size_one != one->size())
    {
        __builtin_trap();
    }
    if (!nanopb::decode(*one, g_second))
    {
        __builtin_trap();
    }
    auto two = nanopb::encode(g_second, g_two);
    if (!two || two->size() != one->size() ||
        std::memcmp(one->data(), two->data(), one->size()) != 0)
    {
        __builtin_trap();
    }
    return 0;
}
