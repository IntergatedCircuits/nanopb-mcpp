// SPDX-License-Identifier: Zlib
/** \file
 *  \brief Adapt EmbeddedProto to the benchmark harness.
 *
 *  The buffers work on the caller's memory, as a protocol handler encodes
 *  into and decodes from the packet buffer.
 */
#include <cstddef>
#include <cstdint>
#include <cstring>
#include <ReadBufferInterface.h>
#include <WriteBufferInterface.h>
#include BENCH_EAMS_HEADER
#include "bench_list.h"

namespace
{

/** \brief Write into a caller-owned buffer. */
class SpanWriteBuffer final : public ::EmbeddedProto::WriteBufferInterface
{
  public:
    SpanWriteBuffer(std::uint8_t* data, std::uint32_t cap)
        : data_(data), cap_(cap)
    {}
    void clear() override { pos_ = 0; }
    std::uint32_t get_size() const override { return pos_; }
    std::uint32_t get_max_size() const override { return cap_; }
    std::uint32_t get_available_size() const override { return cap_ - pos_; }
    bool push(const std::uint8_t byte) override
    {
        if (pos_ >= cap_)
            return false;
        data_[pos_++] = byte;
        return true;
    }
    using WriteBufferInterface::push;
    bool push(const ::EmbeddedProto::const_bytes_view& bytes) override
    {
        if (bytes.size > cap_ - pos_)
            return false;
        std::memcpy(data_ + pos_, bytes.data, bytes.size);
        pos_ += bytes.size;
        return true;
    }

  private:
    std::uint8_t* data_;
    std::uint32_t cap_;
    std::uint32_t pos_ = 0;
};

/** \brief Read from a caller-owned buffer. */
class SpanReadBuffer final : public ::EmbeddedProto::ReadBufferInterface
{
  public:
    SpanReadBuffer(const std::uint8_t* data, std::uint32_t len)
        : data_(data), len_(len)
    {}
    std::uint32_t get_size() const override { return len_ - pos_; }
    std::uint32_t get_max_size() const override { return len_; }
    bool peek(std::uint8_t& byte) const override
    {
        if (pos_ >= len_)
            return false;
        byte = data_[pos_];
        return true;
    }
    bool peek(const std::uint32_t n, std::uint8_t& byte) const override
    {
        if (pos_ + n >= len_)
            return false;
        byte = data_[pos_ + n];
        return true;
    }
    bool advance() override { return advance(1); }
    bool advance(const std::uint32_t n) override
    {
        if (n > len_ - pos_)
            return false;
        pos_ += n;
        return true;
    }
    bool pop(std::uint8_t& byte) override
    {
        if (pos_ >= len_)
            return false;
        byte = data_[pos_++];
        return true;
    }
    using ReadBufferInterface::peek;
    using ReadBufferInterface::pop;

  private:
    const std::uint8_t* data_;
    std::uint32_t len_;
    std::uint32_t pos_ = 0;
};

} // namespace

#define X(M)                                                                                       \
    static BENCH_EAMS_TYPE(M) g_##M;                                                               \
    extern "C" const std::size_t size_##M = sizeof(g_##M);                                         \
    extern "C" int enc_##M(std::uint8_t* out, std::size_t cap)                                     \
    {                                                                                              \
        SpanWriteBuffer b(out, static_cast<std::uint32_t>(cap));                                   \
        return g_##M.serialize(b) == ::EmbeddedProto::Error::NO_ERRORS                             \
                   ? static_cast<int>(b.get_size())                                                \
                   : -1;                                                                           \
    }                                                                                              \
    extern "C" int dec_##M(const std::uint8_t* in, std::size_t len)                                \
    {                                                                                              \
        SpanReadBuffer b(in, static_cast<std::uint32_t>(len));                                     \
        g_##M.clear();                                                                             \
        return g_##M.deserialize(b) == ::EmbeddedProto::Error::NO_ERRORS ? 0 : -1;                 \
    }
BENCH_MESSAGES(X)
