// SPDX-License-Identifier: Zlib
/** \file
 *  \brief Provide the results of encoding and decoding: `error`, `status` and `result`.
 *
 *  `status` is success or an `error`; `result<T>` is a value or an `error`,
 *  with the interface of `std::expected<T, error>` without exceptions and
 *  without the monadic functions. Both are `[[nodiscard]]` as types, so a
 *  result that is not looked at warns.
 */
#ifndef NANOPB_MCPP_RESULT_HPP
#define NANOPB_MCPP_RESULT_HPP

#include <string_view>

#include <nanopb_mcpp/config.hpp>

namespace nanopb::inline mcpp_v1
{

/** \brief Describe why an operation failed: nanopb's error message.
 *
 *  With `PB_NO_ERRMSG` the message is `"(errmsg disabled)"`.
 */
class error
{
  public:
    /** \brief Construct an error with `message`, a string with static storage. */
    constexpr explicit error(const char* message) noexcept
        : message_(message != nullptr ? message : "(no message)")
    {}

    /** \brief Return the message. */
    [[nodiscard]] constexpr std::string_view message() const noexcept { return message_; }
    /** \brief Return the message, terminated by a NUL character. */
    [[nodiscard]] constexpr const char* c_str() const noexcept { return message_; }

  private:
    const char* message_;
};

/** \brief Hold the outcome of an operation without a value: success or an `error`. */
class [[nodiscard]] status
{
  public:
    using error_type = nanopb::error;

    /** \brief Construct a success. */
    constexpr status() noexcept = default;
    /** \brief Construct a failure with `e`. */
    // NOLINTNEXTLINE(misc-explicit-constructor,cppcoreguidelines-explicit-constructor)
    constexpr status(nanopb::error e) noexcept
        : error_(e.c_str())
    {}

    /** \brief Return whether the operation succeeded. */
    [[nodiscard]] constexpr bool has_value() const noexcept { return error_ == nullptr; }
    /** \brief Return whether the operation succeeded. */
    constexpr explicit operator bool() const noexcept { return error_ == nullptr; }
    /** \brief Return the error; the operation must have failed (asserted). */
    [[nodiscard]] constexpr nanopb::error error() const noexcept
    {
        NANOPB_MCPP_ASSERT(error_ != nullptr);
        return nanopb::error(error_);
    }

  private:
    const char* error_ = nullptr;
};

/** \brief Hold the value of a successful operation, or the `error` of a failed one.
 *
 *  The interface is that of `std::expected<T, nanopb::error>`, except
 *  `value()`, which would throw, and the monadic functions. `*` and `->`
 *  of a failure are unchecked, as in the standard library, and call
 *  `NANOPB_MCPP_ASSERT`; they then reach a zero value.
 */
template <class T>
class [[nodiscard]] result
{
  public:
    using value_type = T;
    using error_type = nanopb::error;

    /** \brief Construct a success holding `value`. */
    // NOLINTNEXTLINE(misc-explicit-constructor,cppcoreguidelines-explicit-constructor)
    constexpr result(const T& value) noexcept
        : value_(value)
    {}
    /** \brief Construct a failure with `e`. */
    // NOLINTNEXTLINE(misc-explicit-constructor,cppcoreguidelines-explicit-constructor)
    constexpr result(nanopb::error e) noexcept
        : error_(e.c_str())
    {}

    /** \brief Return whether the operation succeeded. */
    [[nodiscard]] constexpr bool has_value() const noexcept { return error_ == nullptr; }
    /** \brief Return whether the operation succeeded. */
    constexpr explicit operator bool() const noexcept { return error_ == nullptr; }
    /** \brief Return the value; the operation must have succeeded (asserted). */
    [[nodiscard]] constexpr const T& operator*() const noexcept
    {
        NANOPB_MCPP_ASSERT(error_ == nullptr);
        return value_;
    }
    /** \brief Return the value; the operation must have succeeded (asserted). */
    [[nodiscard]] constexpr const T* operator->() const noexcept
    {
        NANOPB_MCPP_ASSERT(error_ == nullptr);
        return &value_;
    }
    /** \brief Return the value on success, else `fallback`. */
    [[nodiscard]] constexpr T value_or(const T& fallback) const noexcept
    {
        return error_ == nullptr ? value_ : fallback;
    }
    /** \brief Return the error; the operation must have failed (asserted). */
    [[nodiscard]] constexpr nanopb::error error() const noexcept
    {
        NANOPB_MCPP_ASSERT(error_ != nullptr);
        return nanopb::error(error_);
    }

  private:
    T value_{};
    const char* error_ = nullptr;
};

} // namespace nanopb::inline mcpp_v1

#endif // NANOPB_MCPP_RESULT_HPP
