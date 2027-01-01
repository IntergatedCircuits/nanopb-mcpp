// SPDX-License-Identifier: Zlib
/** \file
 *  \brief Encode and decode generated messages: `nanopb::encode()`, `nanopb::decode()`.
 *
 *  Generated headers include this file and `pb.h` only, not `pb_encode.h` or
 *  `pb_decode.h`. The free functions here are templates over the message
 *  type; they call one compiled function per operation with the message's
 *  descriptor, so a program holds one copy of nanopb's encoder and decoder
 *  however many message types it uses.
 *
 *  The functions are stateless and safe to call from several threads on
 *  different messages.
 */
#ifndef NANOPB_MCPP_RUNTIME_HPP
#define NANOPB_MCPP_RUNTIME_HPP

#include <array>
#include <cstddef>
#include <cstdint>
#include <cstring>
#include <span>
#include <type_traits>

#include <nanopb_mcpp/config.hpp>
#include <nanopb_mcpp/enum.hpp>
#include <nanopb_mcpp/map.hpp>
#include <nanopb_mcpp/result.hpp>
#include <nanopb_mcpp/storage.hpp>
#include <pb.h>

namespace nanopb::inline mcpp_v1
{

namespace mcpp_detail
{

// The functions that depend on the nanopb configuration live in a namespace
// named after it, so that code built with another configuration fails to link.
inline namespace NANOPB_MCPP_ABI
{

/** \brief Encode `msg`, described by `fields`, into at most `size` octets at `data`.
 *
 *  \param written Set to the number of octets written on success.
 *  \return `nullptr` on success, else nanopb's error message.
 */
const char* encode_buffer(const pb_msgdesc_t* fields, const void* msg, std::uint8_t* data,
                          std::size_t size, std::size_t* written) noexcept;

/** \brief Encode `msg`, described by `fields`, into a nanopb output stream.
 *
 *  \return `nullptr` on success, else nanopb's error message.
 */
const char* encode_stream(const pb_msgdesc_t* fields, const void* msg,
                          pb_ostream_t* stream) noexcept;

#ifndef PB_BUFFER_ONLY
/** \brief Receive one piece of an encoding for `encode_sink()`; return `false` to stop. */
using sink_function = bool (*)(void* context, const std::uint8_t* data, std::size_t size) noexcept;

/** \brief Encode `msg`, described by `fields`, calling `sink` with each piece.
 *
 *  \return `nullptr` on success, else nanopb's error message.
 */
const char* encode_sink(const pb_msgdesc_t* fields, const void* msg, sink_function sink,
                        void* context) noexcept;
#endif

/** \brief Compute the encoded size of `msg`, described by `fields`.
 *
 *  \return `nullptr` on success, else nanopb's error message.
 */
const char* encoded_size(const pb_msgdesc_t* fields, const void* msg, std::size_t* size) noexcept;

/** \brief Decode `size` octets at `data` into `msg` of `msg_size` octets, described by `fields`.
 *
 *  On failure every octet of `msg` is set to zero.
 *
 *  \return `nullptr` on success, else nanopb's error message.
 */
const char* decode_buffer(const pb_msgdesc_t* fields, void* msg, std::size_t msg_size,
                          const std::uint8_t* data, std::size_t size) noexcept;

/** \brief Decode a message from a nanopb input stream into `msg` of `msg_size` octets.
 *
 *  On failure every octet of `msg` is set to zero.
 *
 *  \return `nullptr` on success, else nanopb's error message.
 */
const char* decode_stream(const pb_msgdesc_t* fields, void* msg, std::size_t msg_size,
                          pb_istream_t* stream) noexcept;

/** \brief Record `message` as the error of `stream`, unless it holds one, as nanopb does. */
void set_stream_error(pb_istream_t* stream, const char* message) noexcept;

} // namespace NANOPB_MCPP_ABI

/** \brief Reach the storage of the member types, for descriptors and decoding.
 *
 *  Every member type befriends this class. The offsets let the generated
 *  descriptors point nanopb at the flag, count or tag and at the data
 *  inside a member.
 */
struct access
{
    /** \brief Return the offset of the value in a `nanopb::optional`. */
    template <class Optional>
    static constexpr std::size_t optional_value_offset() noexcept
    {
        return offsetof(Optional, value_);
    }
    /** \brief Return the offset of the count in a `nanopb::inplace_vector`. */
    template <class Vector>
    static constexpr std::size_t vector_count_offset() noexcept
    {
        return offsetof(Vector, count_);
    }
    /** \brief Return the offset of the items in a `nanopb::inplace_vector`. */
    template <class Vector>
    static constexpr std::size_t vector_items_offset() noexcept
    {
        return offsetof(Vector, items_);
    }
    /** \brief Return the size of the items of a `nanopb::inplace_vector`, padding excluded. */
    template <class Vector>
    static constexpr std::size_t vector_items_size() noexcept
    {
        return sizeof(Vector::items_);
    }
    /** \brief Return the offset of the count of the entries in a `nanopb::inplace_map`. */
    template <class Map>
    static constexpr std::size_t map_count_offset() noexcept
    {
        return offsetof(Map, entries_) + vector_count_offset<decltype(Map::entries_)>();
    }
    /** \brief Return the offset of the entries in a `nanopb::inplace_map`. */
    template <class Map>
    static constexpr std::size_t map_items_offset() noexcept
    {
        return offsetof(Map, entries_) + vector_items_offset<decltype(Map::entries_)>();
    }
    /** \brief Return the offset of the key in a `nanopb::map_entry`. */
    template <class Entry>
    static constexpr std::size_t entry_key_offset() noexcept
    {
        return offsetof(Entry, key_);
    }
    /** \brief Return the offset of the value in a `nanopb::map_entry`. */
    template <class Entry>
    static constexpr std::size_t entry_value_offset() noexcept
    {
        return offsetof(Entry, value_);
    }
    /** \brief Return the offset of the case in a generated oneof class. */
    template <class Oneof>
    static constexpr std::size_t oneof_case_offset() noexcept
    {
        return offsetof(Oneof, which_);
    }
    /** \brief Return the offset of the union in a generated oneof class. */
    template <class Oneof>
    static constexpr std::size_t oneof_union_offset() noexcept
    {
        return offsetof(Oneof, u_);
    }
    /** \brief Keep the last entry of each key in a decoded `nanopb::inplace_map`. */
    template <class Map>
    static constexpr void keep_last_of_each_key(Map& map) noexcept
    {
        map.keep_last_of_each_key();
    }
};

/** \brief Return whether every item of `items`, a repeated `bytes` field, holds at most its bound.
 *
 *  nanopb checks the length of an item against the item size, which is also
 *  the distance between items and so includes the padding after the octets
 *  of an `inplace_bytes<N>` whose `N` is not a multiple of the alignment of
 *  `pb_size_t`. The decoder then accepts up to that padding more octets
 *  than `N`; this check finds such an item. Without padding it is `true` at
 *  compile time.
 */
template <class Vector>
[[nodiscard]] constexpr bool repeated_bytes_fit(const Vector& items) noexcept
{
    using bytes_type = Vector::value_type;
    static_assert(is_inplace_bytes<bytes_type>::value, "a repeated bytes field");
    if constexpr (sizeof(bytes_type) == access::vector_items_offset<bytes_type>() +
                                            access::vector_items_size<bytes_type>())
    {
        return true;
    }
    else
    {
        for (const bytes_type& item : items)
        {
            if (item.size() > bytes_type::capacity())
            {
                return false;
            }
        }
        return true;
    }
}

/** \brief Return the error of a decoded repeated `bytes` item over its bound, as nanopb's. */
[[nodiscard]] constexpr const char* bytes_overflow() noexcept
{
#ifdef PB_NO_ERRMSG
    return "(errmsg disabled)";
#else
    return "bytes overflow";
#endif
}

/** \brief Describe a generated message; the generator specializes it for each message.
 *
 *  A specialization has `is_message = true` and `normalize()`, which runs
 *  after nanopb has decoded a message: it keeps the last entry of each key
 *  in the maps, and returns `false` if an item of a repeated `bytes` field
 *  holds more octets than its bound (`repeated_bytes_fit()`), in the
 *  message or in a message it stores.
 */
template <class M>
struct message_traits
{
    static constexpr bool is_message = false;
};

} // namespace mcpp_detail

/** \brief Accept the messages generated by nanopb-mcpp. */
template <class M>
concept message = mcpp_detail::message_traits<M>::is_message;

/** \brief A buffer that holds every encoding of `M`: `M::max_encoded_size` octets.
 *
 *  `max_encoded_size` assumes enum fields hold values of their enum; an
 *  enum field set to another value can encode longer, and `encode()` then
 *  reports that the buffer is full.
 */
template <message M>
using buffer_for = std::array<std::uint8_t, M::max_encoded_size>;

/** \brief Encode `msg` into `out`.
 *
 *  \return The encoded octets, a prefix of `out`, or the error: `out` too
 *          short, or a field that nanopb cannot encode (a string without
 *          terminator written through `data()`).
 */
template <message M>
[[nodiscard]] result<std::span<const std::uint8_t>> encode(const M& msg,
                                                           std::span<std::uint8_t> out) noexcept
{
    std::size_t written = 0;
    const char* reason = mcpp_detail::encode_buffer(MessageDescriptor<M>::fields(), &msg,
                                                    out.data(), out.size(), &written);
    if (reason != nullptr)
    {
        return error(reason);
    }
    return std::span<const std::uint8_t>(out.first(written));
}

/** \brief Encode `msg` into a nanopb output stream. */
template <message M>
[[nodiscard]] status encode(const M& msg, pb_ostream_t& stream) noexcept
{
    const char* reason = mcpp_detail::encode_stream(MessageDescriptor<M>::fields(), &msg, &stream);
    if (reason != nullptr)
    {
        return error(reason);
    }
    return {};
}

#ifndef PB_BUFFER_ONLY
/** \brief Encode `msg` to `sink`, in pieces.
 *
 *  `sink` is called with each piece as `std::span<const std::uint8_t>` and
 *  returns `true` to go on or `false` to stop the encoding with an error.
 *  Not available with `PB_BUFFER_ONLY`, where nanopb streams have no
 *  callback.
 */
template <message M, class Sink>
    requires std::is_invocable_r_v<bool, Sink&, std::span<const std::uint8_t>>
// The sink is called, not stored. NOLINTNEXTLINE(cppcoreguidelines-missing-std-forward)
[[nodiscard]] status encode(const M& msg, Sink&& sink) noexcept
{
    using sink_type = std::remove_reference_t<Sink>;
    const mcpp_detail::sink_function write = [](void* context, const std::uint8_t* data,
                                                std::size_t size) noexcept -> bool
    {
        sink_type& target = *static_cast<sink_type*>(context);
        return static_cast<bool>(target(std::span<const std::uint8_t>(data, size)));
    };
    // the sink is called through a pointer to it; a const one keeps its type
    void* context = const_cast<void*>( // NOLINT(cppcoreguidelines-pro-type-const-cast)
        static_cast<const void*>(&sink));
    const char* reason =
        mcpp_detail::encode_sink(MessageDescriptor<M>::fields(), &msg, write, context);
    if (reason != nullptr)
    {
        return error(reason);
    }
    return {};
}
#endif

/** \brief Compute the number of octets `encode()` writes for `msg`.
 *
 *  \return The size, or the error that `encode()` would report.
 */
template <message M>
[[nodiscard]] result<std::size_t> encoded_size(const M& msg) noexcept
{
    std::size_t size = 0;
    const char* reason = mcpp_detail::encoded_size(MessageDescriptor<M>::fields(), &msg, &size);
    if (reason != nullptr)
    {
        return error(reason);
    }
    return size;
}

namespace mcpp_detail
{

/** \brief The octets of `M` to clear before decoding: none for a message without fields. */
template <class M>
inline constexpr std::size_t stored_size = std::is_empty_v<M> ? 0 : sizeof(M);

/** \brief Finish the decoding of `out` that nanopb has done.
 *
 *  \return `nullptr` on success, else the error; `out` is then all zero.
 */
template <message M>
[[nodiscard]] const char* finish_decode(M& out) noexcept
{
    if (message_traits<M>::normalize(out))
    {
        return nullptr;
    }
    std::memset(static_cast<void*>(&out), 0, sizeof(M));
    return bytes_overflow();
}

} // namespace mcpp_detail

/** \brief Decode `in` into `out`.
 *
 *  `out` is replaced, not merged into. Of a key that occurs more than once
 *  in a map, the last value is kept. A `bytes` field, repeated or not,
 *  with more octets than its bound fails with nanopb's "bytes overflow".
 *  On failure `out` equals `M{}`.
 */
template <message M>
[[nodiscard]] status decode(std::span<const std::uint8_t> in, M& out) noexcept
{
    const char* reason = mcpp_detail::decode_buffer(
        MessageDescriptor<M>::fields(), &out, mcpp_detail::stored_size<M>, in.data(), in.size());
    if (reason == nullptr)
    {
        reason = mcpp_detail::finish_decode(out);
    }
    if (reason != nullptr)
    {
        return error(reason);
    }
    return {};
}

/** \brief Decode a message from a nanopb input stream into `out`, as the span overload. */
template <message M>
[[nodiscard]] status decode(pb_istream_t& stream, M& out) noexcept
{
    const char* reason = mcpp_detail::decode_stream(MessageDescriptor<M>::fields(), &out,
                                                    mcpp_detail::stored_size<M>, &stream);
    if (reason == nullptr)
    {
        reason = mcpp_detail::finish_decode(out);
        if (reason != nullptr)
        {
            mcpp_detail::set_stream_error(&stream, reason);
        }
    }
    if (reason != nullptr)
    {
        return error(reason);
    }
    return {};
}

namespace mcpp_detail
{

/** \brief Return the largest of the given sizes. */
[[nodiscard]] constexpr std::size_t size_max(std::size_t a) noexcept
{
    return a;
}

/** \brief Return the largest of the given sizes. */
template <class... Rest>
[[nodiscard]] constexpr std::size_t size_max(std::size_t a, std::size_t b, Rest... rest) noexcept
{
    return size_max(a > b ? a : b, static_cast<std::size_t>(rest)...);
}

} // namespace mcpp_detail

} // namespace nanopb::inline mcpp_v1

#endif // NANOPB_MCPP_RUNTIME_HPP
