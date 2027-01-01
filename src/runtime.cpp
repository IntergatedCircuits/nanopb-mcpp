// SPDX-License-Identifier: Zlib
/** \file
 *  \brief Encode and decode generated messages with nanopb.
 */
#include <cstdint>
#include <cstring>

#include <nanopb_mcpp/config.hpp>
#include <nanopb_mcpp/runtime.hpp>
#include <pb.h>
#include <pb_decode.h>
#include <pb_encode.h>

#ifdef __GNUC__
#define NANOPB_MCPP_ALWAYS_INLINE [[gnu::always_inline]] inline
#else
#define NANOPB_MCPP_ALWAYS_INLINE inline
#endif

// The functions depend on the nanopb configuration: see NANOPB_MCPP_ABI.
namespace nanopb::inline mcpp_v1::mcpp_detail::inline NANOPB_MCPP_ABI
{

const char* encode_buffer(const pb_msgdesc_t* fields, const void* msg, std::uint8_t* data,
                          std::size_t size, std::size_t* written) noexcept
{
    pb_ostream_t stream = pb_ostream_from_buffer(data, size);
    if (!pb_encode(&stream, fields, msg))
    {
        return PB_GET_ERROR(&stream);
    }
    *written = stream.bytes_written;
    return nullptr;
}

const char* encode_stream(const pb_msgdesc_t* fields, const void* msg,
                          pb_ostream_t* stream) noexcept
{
    if (!pb_encode(stream, fields, msg))
    {
        return PB_GET_ERROR(stream);
    }
    return nullptr;
}

#ifndef PB_BUFFER_ONLY
namespace
{

/** \brief Hold the sink of `encode_sink()` for the stream callback. */
struct sink_state
{
    sink_function sink;
    void* context;
};

bool write_to_sink(pb_ostream_t* stream, // NOLINT(misc-const-correctness): nanopb's signature
                   const pb_byte_t* data, std::size_t size)
{
    const auto* state = static_cast<const sink_state*>(stream->state);
    return state->sink(state->context, data, size);
}

} // namespace

const char* encode_sink(const pb_msgdesc_t* fields, const void* msg, sink_function sink,
                        void* context) noexcept
{
    sink_state state{.sink = sink, .context = context};
    pb_ostream_t stream{};
    stream.callback = &write_to_sink;
    stream.state = &state;
    stream.max_size = SIZE_MAX;
    return encode_stream(fields, msg, &stream);
}
#endif

const char* encoded_size(const pb_msgdesc_t* fields, const void* msg, std::size_t* size) noexcept
{
    pb_ostream_t stream = PB_OSTREAM_SIZING;
    if (!pb_encode(&stream, fields, msg))
    {
        return PB_GET_ERROR(&stream);
    }
    *size = stream.bytes_written;
    return nullptr;
}

namespace
{

/** \brief Decode for `decode_buffer()` and `decode_stream()`, without the cost of a call. */
NANOPB_MCPP_ALWAYS_INLINE const char* decode_into(const pb_msgdesc_t* fields, void* msg,
                                                  std::size_t msg_size,
                                                  pb_istream_t* stream) noexcept
{
    // Every member type is empty when all its octets are zero, and proto3
    // fields have no other default. nanopb's own initialization skips the
    // elements of a fixed_count array (it only clears the count of a
    // repeated field), so zero the whole message instead, nested ones
    // included, and tell nanopb not to initialize it again.
    if (msg_size != 0)
    {
        std::memset(msg, 0, msg_size);
    }
    if (!pb_decode_ex(stream, fields, msg, PB_DECODE_NOINIT))
    {
        // nanopb leaves a partly decoded message, possibly with a count one
        // above the bound of a repeated field.
        std::memset(msg, 0, msg_size);
        return PB_GET_ERROR(stream);
    }
    return nullptr;
}

} // namespace

const char* decode_buffer(const pb_msgdesc_t* fields, void* msg, std::size_t msg_size,
                          const std::uint8_t* data, std::size_t size) noexcept
{
    pb_istream_t stream = pb_istream_from_buffer(data, size);
    return decode_into(fields, msg, msg_size, &stream);
}

const char* decode_stream(const pb_msgdesc_t* fields, void* msg, std::size_t msg_size,
                          pb_istream_t* stream) noexcept
{
    return decode_into(fields, msg, msg_size, stream);
}

void set_stream_error(pb_istream_t* stream, const char* message) noexcept
{
    PB_SET_ERROR(stream, message);
#ifdef PB_NO_ERRMSG
    static_cast<void>(message);
#endif
}

} // namespace nanopb::inline mcpp_v1::mcpp_detail::inline NANOPB_MCPP_ABI
