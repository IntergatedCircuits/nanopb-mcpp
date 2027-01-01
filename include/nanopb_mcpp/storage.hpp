// SPDX-License-Identifier: Zlib
/** \file
 *  \brief Provide the member types of generated messages.
 *
 *  Each type holds what nanopb expects for its kind of field, so that a
 *  message built from them can be described by a `pb_msgdesc_t`:
 *  `inplace_string<N>` is `char[N + 1]`, `inplace_vector<T, N>` is a
 *  `pb_size_t` count before `T[N]`, `inplace_bytes<N>` is that vector of
 *  octets and has the layout of `PB_BYTES_ARRAY_T(N)`, and `optional<T>` is a
 *  `bool` before `T`. All of them are trivially copyable and standard layout,
 *  and start out empty.
 *
 *  The interfaces follow the standard library where it has a counterpart
 *  (`std::string`, `std::inplace_vector`, `std::optional`), without
 *  exceptions: every operation that can fail on the bound is named
 *  `try_...`, is `[[nodiscard]]`, and leaves the object unchanged when it
 *  fails. Brace initialization takes constants only and checks them against
 *  the bound at compile time.
 */
#ifndef NANOPB_MCPP_STORAGE_HPP
#define NANOPB_MCPP_STORAGE_HPP

#include <array>
#include <concepts>
#include <cstddef>
#include <cstdint>
#include <cstdlib>
#include <cstring>
#include <iterator>
#include <optional>
#include <ranges>
#include <span>
#include <utility>
#include <initializer_list>
#include <string_view>
#include <type_traits>

#include <nanopb_mcpp/config.hpp>
#include <pb.h>

namespace nanopb::inline mcpp_v1
{

/** \brief Accept a range whose elements convert to `T` and whose length is known in advance.
 *
 *  The range is sized, or it is a forward range, which can be counted and
 *  then read. A single-pass input range of unknown length, such as
 *  `std::views::istream`, is refused: its elements cannot be counted
 *  without consuming them, so a container could not stay unchanged when
 *  they do not fit. This is the one difference from the standard's
 *  `container-compatible-range`.
 */
template <class R, class T>
concept compatible_range =
    std::ranges::input_range<R> && std::convertible_to<std::ranges::range_reference_t<R>, T> &&
    (std::ranges::sized_range<R> || std::ranges::forward_range<R>);

namespace mcpp_detail
{

struct access;

#if defined(_MSC_VER) && !defined(__clang__)
// Not constexpr: they fail a constant evaluation, and abort outside of one,
// see NANOPB_MCPP_CONSTEVAL.
/** \brief Reject a string literal that holds a NUL character. */
[[noreturn]] inline void string_literal_contains_nul()
{
    std::abort();
}
/** \brief Reject an initializer with more items than the bound. */
[[noreturn]] inline void initializer_exceeds_bound()
{
    std::abort();
}
/** \brief Reject a map initializer that names a key twice. */
[[noreturn]] inline void initializer_repeats_key()
{
    std::abort();
}
#else
/** \brief Fail the constant evaluation of a string literal that holds a NUL character. */
void string_literal_contains_nul(); // NOLINT: never defined on purpose
/** \brief Fail the constant evaluation of an initializer with more items than the bound. */
void initializer_exceeds_bound(); // NOLINT: never defined on purpose
/** \brief Fail the constant evaluation of a map initializer that names a key twice. */
void initializer_repeats_key(); // NOLINT: never defined on purpose
#endif

/** \brief Copy `n` objects from `src` to `dst`, which may overlap. */
template <class T>
constexpr void move_items(T* dst, const T* src, std::size_t n) noexcept
{
    if (std::is_constant_evaluated())
    {
        // only pointers into one array may be ordered in a constant expression
        bool backward = false;
        for (std::size_t k = 1; k < n && !backward; ++k)
        {
#ifdef __clang__
            // Clang refuses to compare with the address of a string literal;
            // what it cannot compare does not overlap
            backward = __builtin_constant_p(src + k == dst) && src + k == dst;
#else
            backward = src + k == dst;
#endif
        }
        if (backward)
        {
            for (std::size_t i = n; i != 0; --i)
            {
                dst[i - 1] = src[i - 1];
            }
        }
        else
        {
            for (std::size_t i = 0; i < n; ++i)
            {
                dst[i] = src[i];
            }
        }
    }
    else if (n != 0)
    {
        std::memmove(static_cast<void*>(dst), static_cast<const void*>(src), n * sizeof(T));
    }
}

/** \brief Return whether `s` holds a NUL character. */
constexpr bool contains_nul(std::string_view s) noexcept
{
    if (std::is_constant_evaluated())
    {
        // <algorithm> is not among the runtime's headers.
        // NOLINTNEXTLINE(readability-use-anyofallof)
        for (const char character : s)
        {
            if (character == '\0')
            {
                return true;
            }
        }
        return false;
    }
    return !s.empty() && std::memchr(s.data(), 0, s.size()) != nullptr;
}

/** \brief Return the number of elements of `rg`, a sized or a forward range. */
template <class R>
constexpr std::size_t range_length(R& rg) noexcept
{
    if constexpr (std::ranges::sized_range<R>)
    {
        return static_cast<std::size_t>(std::ranges::size(rg));
    }
    else
    {
        return static_cast<std::size_t>(std::ranges::distance(rg));
    }
}

/** \brief Tell whether the elements of `R` can be copied from `std::ranges::data()` as `T`. */
template <class R, class T>
inline constexpr bool copies_contiguously =
    std::ranges::contiguous_range<R> &&
    std::is_same_v<std::remove_cv_t<std::ranges::range_value_t<R>>, T> &&
    std::is_trivially_copyable_v<T>;

} // namespace mcpp_detail

/** \brief Hold a string of at most `N` characters, terminated by a NUL character.
 *
 *  The layout is `char[N + 1]`, as nanopb stores a `string` field. A string
 *  literal initializes it at compile time and fails to compile when it is
 *  longer than `N` characters or holds a NUL character. Run-time values go
 *  through the `try_...` members, which refuse such values and then leave
 *  the string unchanged.
 *
 *  `size()` counts the characters up to the terminator, at most `N`.
 */
template <std::size_t N>
class inplace_string
{
    static_assert(sizeof(std::array<char, N + 1>) == N + 1,
                  "nanopb::inplace_string: std::array<char, N + 1> has padding");

  public:
    using value_type = char;
    using size_type = std::size_t;
    using const_iterator = const char*;
    using iterator = const_iterator;

    /** \brief Construct an empty string. */
    constexpr inplace_string() noexcept = default;

    /** \brief Construct the string from a string literal, checked at compile time.
     *
     *  A literal of more than `N` characters fails a `static_assert`; one that
     *  holds a NUL character fails the constant evaluation.
     */
    template <std::size_t M>
    // NOLINTNEXTLINE(misc-explicit-constructor,cppcoreguidelines-explicit-constructor)
    NANOPB_MCPP_CONSTEVAL inplace_string(const char (&literal)[M]) noexcept
    {
        static_assert(M >= 1 && M - 1 <= N,
                      "nanopb::inplace_string: string literal over the bound");
        for (std::size_t i = 0; i + 1 < M; ++i)
        {
            if (literal[i] == '\0')
            {
                mcpp_detail::string_literal_contains_nul();
            }
            buf_[i] = literal[i];
        }
    }

    /** \brief Return `N`, the largest number of characters the string holds. */
    [[nodiscard]] static constexpr size_type capacity() noexcept { return N; }
    /** \brief Return `N`, the largest number of characters the string holds. */
    [[nodiscard]] static constexpr size_type max_size() noexcept { return N; }

    /** \brief Return the number of characters before the terminator, at most `N`. */
    [[nodiscard]] constexpr size_type size() const noexcept
    {
        if (!std::is_constant_evaluated())
        {
            const void* end = std::memchr(buf_.data(), 0, N);
            return end != nullptr
                       ? static_cast<size_type>(static_cast<const char*>(end) - buf_.data())
                       : N;
        }
        size_type length = 0;
        while (length < N && buf_[length] != '\0')
        {
            ++length;
        }
        return length;
    }
    /** \brief Return the number of characters before the terminator, at most `N`. */
    [[nodiscard]] constexpr size_type length() const noexcept { return size(); }
    /** \brief Return whether the string holds no characters. */
    [[nodiscard]] constexpr bool empty() const noexcept { return buf_[0] == '\0'; }

    /** \brief Return the characters, terminated by a NUL character. */
    [[nodiscard]] constexpr const char* c_str() const noexcept NANOPB_MCPP_LIFETIMEBOUND
    {
        return buf_.data();
    }
    /** \brief Return the characters. */
    [[nodiscard]] constexpr const char* data() const noexcept NANOPB_MCPP_LIFETIMEBOUND
    {
        return buf_.data();
    }
    /** \brief Return the `N + 1` characters for writing; keep a NUL character among them. */
    [[nodiscard]] constexpr char* data() noexcept NANOPB_MCPP_LIFETIMEBOUND { return buf_.data(); }
    /** \brief Return a view of the characters; it shows later changes of the string. */
    [[nodiscard]] constexpr std::string_view view() const noexcept NANOPB_MCPP_LIFETIMEBOUND
    {
        return {buf_.data(), size()};
    }
    /** \brief Return a view of the characters, as `view()`. */
    // NOLINTNEXTLINE(misc-explicit-constructor,cppcoreguidelines-explicit-constructor)
    constexpr operator std::string_view() const noexcept NANOPB_MCPP_LIFETIMEBOUND
    {
        return view();
    }
    [[nodiscard]] constexpr const_iterator begin() const noexcept NANOPB_MCPP_LIFETIMEBOUND
    {
        return buf_.data();
    }
    [[nodiscard]] constexpr const_iterator end() const noexcept NANOPB_MCPP_LIFETIMEBOUND
    {
        return buf_.data() + size();
    }

    /** \brief Remove all characters. */
    constexpr void clear() noexcept { buf_[0] = '\0'; }

    /** \brief Replace the characters with `s`.
     *
     *  \return `false` if `s` is longer than `N` characters or holds a NUL
     *          character; the string is then unchanged.
     */
    [[nodiscard]] constexpr bool try_assign(std::string_view s) noexcept
    {
        if (s.size() > N || mcpp_detail::contains_nul(s))
        {
            return false;
        }
        mcpp_detail::move_items(buf_.data(), s.data(), s.size());
        buf_[s.size()] = '\0';
        return true;
    }

    /** \brief Replace the characters with those of `rg`, as `std::string::assign_range()`.
     *
     *  `rg` may be the string itself. A sized range that can be read only once
     *  is first copied to a buffer of `N` characters on the stack.
     *
     *  \return `false` if `rg` has more than `N` characters or holds a NUL
     *          character; the string is then unchanged.
     */
    template <compatible_range<char> R>
    // rg is read more than once. NOLINTNEXTLINE(cppcoreguidelines-missing-std-forward)
    [[nodiscard]] constexpr bool try_assign_range(R&& rg) noexcept
    {
        const size_type length = mcpp_detail::range_length(rg);
        if (length > N)
        {
            return false;
        }
        if constexpr (mcpp_detail::copies_contiguously<R, char>)
        {
            return try_assign(std::string_view(std::ranges::data(rg), length));
        }
        else if constexpr (std::ranges::forward_range<R>)
        {
            for (auto&& character : rg)
            {
                if (static_cast<char>(character) == '\0')
                {
                    return false;
                }
            }
            size_type pos = 0;
            for (auto&& character : rg)
            {
                buf_[pos++] = static_cast<char>(character);
            }
            buf_[length] = '\0';
            return true;
        }
        else
        {
            std::array<char, N> staged{};
            size_type pos = 0;
            for (auto&& character : rg)
            {
                staged[pos++] = static_cast<char>(character);
            }
            return try_assign(std::string_view(staged.data(), length));
        }
    }

    /** \brief Replace the characters with those of `[first, last)`, as `std::string::assign()`.
     *
     *  \return `false` if there are more than `N` characters or one is a NUL
     *          character; the string is then unchanged.
     */
    template <std::forward_iterator It>
        requires std::convertible_to<std::iter_reference_t<It>, char>
    [[nodiscard]] constexpr bool try_assign(It first, It last) noexcept
    {
        return try_assign_range(std::ranges::subrange<It>(first, last));
    }

    /** \brief Replace the characters with `n` copies of `ch`.
     *
     *  \return `false` if `n` exceeds `N`, or `n` is not zero and `ch` is the
     *          NUL character; the string is then unchanged.
     */
    [[nodiscard]] constexpr bool try_assign(size_type n, char ch) noexcept
    {
        if (n > N || (n != 0 && ch == '\0'))
        {
            return false;
        }
        for (size_type i = 0; i < n; ++i)
        {
            buf_[i] = ch;
        }
        buf_[n] = '\0';
        return true;
    }

    /** \brief Replace the characters with those of `il`, held in variables.
     *
     *  A list of constants is checked at compile time by the constructor from
     *  a string literal instead.
     *
     *  \return `false` if `il` has more than `N` characters or holds a NUL
     *          character; the string is then unchanged.
     */
    [[nodiscard]] constexpr bool try_assign(std::initializer_list<char> il) noexcept
    {
        return try_assign_range(il);
    }

    /** \brief Set the number of characters to `n`, adding copies of `ch` or cutting the end.
     *
     *  A string cannot hold a NUL character before its terminator, so growing
     *  it needs a `ch` other than the default NUL; `try_resize(n)` only
     *  shortens.
     *
     *  \return `false` if `n` exceeds `N`, or the string would grow and `ch`
     *          is the NUL character; the string is then unchanged.
     */
    [[nodiscard]] constexpr bool try_resize(size_type n, char ch = '\0') noexcept
    {
        const size_type old = size();
        if (n > N || (n > old && ch == '\0'))
        {
            return false;
        }
        for (size_type i = old; i < n; ++i)
        {
            buf_[i] = ch;
        }
        buf_[n] = '\0';
        return true;
    }

    /** \brief Append `s`.
     *
     *  \return `false` if the result would be longer than `N` characters or `s`
     *          holds a NUL character; the string is then unchanged.
     */
    [[nodiscard]] constexpr bool try_append(std::string_view s) noexcept
    {
        const size_type length = size();
        if (s.size() > N - length || mcpp_detail::contains_nul(s))
        {
            return false;
        }
        mcpp_detail::move_items(buf_.data() + length, s.data(), s.size());
        buf_[length + s.size()] = '\0';
        return true;
    }

    /** \brief Compare the characters with `b`. */
    friend constexpr bool operator==(const inplace_string& a, std::string_view b) noexcept
    {
        return a.view() == b;
    }
    /** \brief Compare the characters with a string literal. */
    template <std::size_t M>
    friend constexpr bool operator==(const inplace_string& a, const char (&literal)[M]) noexcept
    {
        return a.view() == std::string_view(literal);
    }
    /** \brief Compare the characters of two strings. */
    friend constexpr bool operator==(const inplace_string& a, const inplace_string& b) noexcept
    {
        return a.view() == b.view();
    }
    /** \brief Compare the characters of two strings of any bound. */
    template <std::size_t M>
    friend constexpr bool operator==(const inplace_string& a, const inplace_string<M>& b) noexcept
    {
        return a.view() == b.view();
    }

  private:
    friend struct mcpp_detail::access;
    std::array<char, N + 1> buf_{};
};

/** \brief Hold at most `N` items of `T`, with the interface of `std::inplace_vector`.
 *
 *  The count precedes the items, as nanopb stores a repeated field. The
 *  operations that throw in `std::inplace_vector` are left out or become
 *  `try_...` members: `try_push_back()` and `try_emplace_back()` return
 *  `nullptr` when the container is full; `try_assign_range()`,
 *  `try_assign()` and `try_resize()` return `false` when the items do not
 *  fit, and the container is then unchanged. `operator[]`, `front()`,
 *  `back()`, `pop_back()` and `erase()` are unchecked, as in the standard
 *  library, and call `NANOPB_MCPP_ASSERT`; `pop_back()` on an empty
 *  container does nothing.
 *
 *  A brace-enclosed list of constants initializes it at compile time and
 *  fails to compile when it has more than `N` items.
 *
 *  `Tag` only makes a distinct type and changes neither layout nor
 *  behaviour: `inplace_bytes<N>`, the octets of a `bytes` field, is
 *  `inplace_vector<std::uint8_t, N, bytes_tag>`, so that overloads and
 *  generic code tell it from a repeated field of 8-bit integers.
 */
template <class T, std::size_t N, class Tag = void>
class inplace_vector
{
    static_assert(N >= 1, "nanopb::inplace_vector: the bound must be at least 1");
    static_assert(N <= static_cast<pb_size_t>(-1),
                  "nanopb::inplace_vector: max_count exceeds pb_size_t");
    static_assert(sizeof(std::array<T, N>) == N * sizeof(T),
                  "nanopb::inplace_vector: std::array<T, N> has padding");

  public:
    using value_type = T;
    using size_type = std::size_t;
    using difference_type = std::ptrdiff_t;
    using reference = T&;
    using const_reference = const T&;
    using pointer = T*;
    using const_pointer = const T*;
    using iterator = T*;
    using const_iterator = const T*;
    /** \brief The tag that tells this type apart from others of the same `T` and `N`. */
    using tag_type = Tag;

    /** \brief Construct an empty container. */
    constexpr inplace_vector() noexcept = default;

    /** \brief Construct the container from constants, checked at compile time.
     *
     *  More than `N` items fail the constant evaluation.
     */
    // NOLINTNEXTLINE(misc-explicit-constructor,cppcoreguidelines-explicit-constructor)
    NANOPB_MCPP_CONSTEVAL inplace_vector(std::initializer_list<T> init) noexcept
    {
        if (init.size() > N)
        {
            mcpp_detail::initializer_exceeds_bound();
        }
        for (const T& item : init)
        {
            items_[count_++] = item;
        }
    }

    /** \brief Return `N`, the largest number of items the container holds. */
    [[nodiscard]] static constexpr size_type capacity() noexcept { return N; }
    /** \brief Return `N`, the largest number of items the container holds. */
    [[nodiscard]] static constexpr size_type max_size() noexcept { return N; }
    /** \brief Return the number of items held. */
    [[nodiscard]] constexpr size_type size() const noexcept { return count_; }
    /** \brief Return whether the container holds no items. */
    [[nodiscard]] constexpr bool empty() const noexcept { return count_ == 0; }

    /** \brief Return the item at `i`; `i` must be less than `size()` (asserted). */
    [[nodiscard]] constexpr T& operator[](size_type i) noexcept NANOPB_MCPP_LIFETIMEBOUND
    {
        NANOPB_MCPP_ASSERT(i < count_);
        return items_[i];
    }
    /** \brief Return the item at `i`; `i` must be less than `size()` (asserted). */
    [[nodiscard]] constexpr const T&
    operator[](size_type i) const noexcept NANOPB_MCPP_LIFETIMEBOUND
    {
        NANOPB_MCPP_ASSERT(i < count_);
        return items_[i];
    }
    /** \brief Return the first item; the container must not be empty (asserted). */
    [[nodiscard]] constexpr T& front() noexcept NANOPB_MCPP_LIFETIMEBOUND
    {
        NANOPB_MCPP_ASSERT(count_ != 0);
        return items_[0];
    }
    /** \brief Return the first item; the container must not be empty (asserted). */
    [[nodiscard]] constexpr const T& front() const noexcept NANOPB_MCPP_LIFETIMEBOUND
    {
        NANOPB_MCPP_ASSERT(count_ != 0);
        return items_[0];
    }
    /** \brief Return the last item; the container must not be empty (asserted). */
    [[nodiscard]] constexpr T& back() noexcept NANOPB_MCPP_LIFETIMEBOUND
    {
        NANOPB_MCPP_ASSERT(count_ != 0);
        return items_[count_ != 0 ? count_ - 1 : 0];
    }
    /** \brief Return the last item; the container must not be empty (asserted). */
    [[nodiscard]] constexpr const T& back() const noexcept NANOPB_MCPP_LIFETIMEBOUND
    {
        NANOPB_MCPP_ASSERT(count_ != 0);
        return items_[count_ != 0 ? count_ - 1 : 0];
    }
    /** \brief Return the `N` items for writing; set the size with `try_resize()`. */
    [[nodiscard]] constexpr T* data() noexcept NANOPB_MCPP_LIFETIMEBOUND { return items_.data(); }
    /** \brief Return the items. */
    [[nodiscard]] constexpr const T* data() const noexcept NANOPB_MCPP_LIFETIMEBOUND
    {
        return items_.data();
    }
    [[nodiscard]] constexpr iterator begin() noexcept NANOPB_MCPP_LIFETIMEBOUND
    {
        return items_.data();
    }
    [[nodiscard]] constexpr iterator end() noexcept NANOPB_MCPP_LIFETIMEBOUND
    {
        return items_.data() + count_;
    }
    [[nodiscard]] constexpr const_iterator begin() const noexcept NANOPB_MCPP_LIFETIMEBOUND
    {
        return items_.data();
    }
    [[nodiscard]] constexpr const_iterator end() const noexcept NANOPB_MCPP_LIFETIMEBOUND
    {
        return items_.data() + count_;
    }
    [[nodiscard]] constexpr const_iterator cbegin() const noexcept NANOPB_MCPP_LIFETIMEBOUND
    {
        return begin();
    }
    [[nodiscard]] constexpr const_iterator cend() const noexcept NANOPB_MCPP_LIFETIMEBOUND
    {
        return end();
    }

    /** \brief Append a copy of `value`.
     *
     *  \return The new item, or `nullptr` if the container holds `N` items
     *          already; it is then unchanged.
     */
    [[nodiscard]] constexpr T* try_push_back(const T& value) noexcept
    {
        if (count_ >= N)
        {
            return nullptr;
        }
        items_[count_] = value;
        return &items_[count_++];
    }

    /** \brief Append an item constructed from `args`, or a zero item without them.
     *
     *  \return The new item, or `nullptr` if the container holds `N` items
     *          already; it is then unchanged.
     */
    template <class... Args>
    [[nodiscard]] constexpr T* try_emplace_back(Args&&... args) noexcept
    {
        if (count_ >= N)
        {
            return nullptr;
        }
        items_[count_] = T(std::forward<Args>(args)...);
        return &items_[count_++];
    }

    /** \brief Replace the items with the elements of `rg`, as
     * `std::inplace_vector::assign_range()`.
     *
     *  The length of `rg` is checked first; only then are the items written.
     *  A contiguous range of `T` may overlap the items held.
     *
     *  \return `false` if `rg` has more than `N` elements; the container is
     *          then unchanged.
     */
    template <compatible_range<T> R>
    // rg is read more than once. NOLINTNEXTLINE(cppcoreguidelines-missing-std-forward)
    [[nodiscard]] constexpr bool try_assign_range(R&& rg) noexcept
    {
        const size_type length = mcpp_detail::range_length(rg);
        if (length > N)
        {
            return false;
        }
        if constexpr (mcpp_detail::copies_contiguously<R, T>)
        {
            mcpp_detail::move_items(items_.data(), std::ranges::data(rg), length);
        }
        else
        {
            size_type pos = 0;
            for (auto&& item : rg)
            {
                items_[pos++] = static_cast<T>(item);
            }
        }
        count_ = static_cast<pb_size_t>(length);
        return true;
    }

    /** \brief Replace the items with those of `[first, last)`, as `std::inplace_vector::assign()`.
     *
     *  \return `false` if there are more than `N` items; the container is then
     *          unchanged.
     */
    template <std::forward_iterator It>
        requires std::convertible_to<std::iter_reference_t<It>, T>
    [[nodiscard]] constexpr bool try_assign(It first, It last) noexcept
    {
        return try_assign_range(std::ranges::subrange<It>(first, last));
    }

    /** \brief Replace the items with `n` copies of `value`, which must not be one of them.
     *
     *  \return `false` if `n` exceeds `N`; the container is then unchanged.
     */
    [[nodiscard]] constexpr bool try_assign(size_type n, const T& value) noexcept
    {
        if (n > N)
        {
            return false;
        }
        for (size_type i = 0; i < n; ++i)
        {
            items_[i] = value;
        }
        count_ = static_cast<pb_size_t>(n);
        return true;
    }

    /** \brief Replace the items with those of `il`, held in variables.
     *
     *  A list of constants is checked at compile time by the constructor
     *  instead.
     *
     *  \return `false` if `il` has more than `N` items; the container is then
     *          unchanged.
     */
    [[nodiscard]] constexpr bool try_assign(std::initializer_list<T> il) noexcept
    {
        return try_assign_range(il);
    }

    /** \brief Set the number of items to `n`; items added are value-initialized (zero).
     *
     *  \return `false` if `n` exceeds `N`; the container is then unchanged.
     */
    [[nodiscard]] constexpr bool try_resize(size_type n) noexcept
    {
        if (n > N)
        {
            return false;
        }
        for (size_type i = count_; i < n; ++i)
        {
            items_[i] = T();
        }
        count_ = static_cast<pb_size_t>(n);
        return true;
    }

    /** \brief Set the number of items to `n`; items added are copies of `value`.
     *
     *  \return `false` if `n` exceeds `N`; the container is then unchanged.
     */
    [[nodiscard]] constexpr bool try_resize(size_type n, const T& value) noexcept
    {
        if (n > N)
        {
            return false;
        }
        for (size_type i = count_; i < n; ++i)
        {
            items_[i] = value;
        }
        count_ = static_cast<pb_size_t>(n);
        return true;
    }

    /** \brief Remove the last item; the container must not be empty (asserted).
     *
     *  On an empty container it does nothing.
     */
    constexpr void pop_back() noexcept
    {
        NANOPB_MCPP_ASSERT(count_ != 0);
        if (count_ != 0)
        {
            --count_;
        }
    }

    /** \brief Remove all items. */
    constexpr void clear() noexcept { count_ = 0; }

    /** \brief Remove the item at `pos`, moving the following items forward.
     *
     *  `pos` must point to an item (asserted); otherwise nothing is removed.
     *
     *  \return An iterator to the item that followed the removed one.
     */
    constexpr iterator erase(const_iterator pos) noexcept { return erase(pos, pos + 1); }

    /** \brief Remove the items of `[first, last)`, moving the following items forward.
     *
     *  The range must lie within the items held (asserted); otherwise nothing
     *  is removed.
     *
     *  \return An iterator to the item that followed the removed ones.
     */
    constexpr iterator erase(const_iterator first, const_iterator last) noexcept
    {
        T* const items = items_.data();
        const bool valid = first >= items && first <= last && last <= items + count_;
        NANOPB_MCPP_ASSERT(valid);
        const auto at = static_cast<size_type>(first - static_cast<const T*>(items));
        if (!valid)
        {
            return items + (at <= count_ ? at : count_);
        }
        const auto removed = static_cast<size_type>(last - first);
        mcpp_detail::move_items(items + at, items + at + removed, count_ - at - removed);
        count_ = static_cast<pb_size_t>(count_ - removed);
        return items + at;
    }

    /** \brief Compare the items held. */
    friend constexpr bool operator==(const inplace_vector& a, const inplace_vector& b) noexcept
    {
        return a == std::span<const T>(b.data(), b.size());
    }
    /** \brief Compare the items with those of a container of the same tag and any bound. */
    template <std::size_t M>
    friend constexpr bool operator==(const inplace_vector& a,
                                     const inplace_vector<T, M, Tag>& b) noexcept
    {
        return a == std::span<const T>(b.data(), b.size());
    }
    /** \brief Compare the items with `b`. */
    friend constexpr bool operator==(const inplace_vector& a, std::span<const T> b) noexcept
    {
        if (a.count_ != b.size())
        {
            return false;
        }
        for (size_type i = 0; i < b.size(); ++i)
        {
            if (!(a.items_[i] == b[i]))
            {
                return false;
            }
        }
        return true;
    }

  private:
    friend struct mcpp_detail::access;
    pb_size_t count_{};
    std::array<T, N> items_{};
};

/** \brief Tag of `inplace_vector` for the octets of a `bytes` field. */
struct bytes_tag
{};

/** \brief Hold at most `N` octets and their count, as `PB_BYTES_ARRAY_T(N)`.
 *
 *  The type of a `bytes` field. It converts to `std::span<const std::uint8_t>`
 *  as any contiguous range does. Its own type, distinct from a repeated
 *  field of 8-bit integers (`inplace_vector<std::uint8_t, N>`), lets
 *  overloads tell the two apart.
 */
template <std::size_t N>
using inplace_bytes = inplace_vector<std::uint8_t, N, bytes_tag>;

/** \brief Hold a value with presence, with the interface of `std::optional`.
 *
 *  The presence flag precedes the value, as nanopb stores a field with
 *  presence. An absent value is zero. `*` and `->` of an empty object are
 *  unchecked, as in the standard library, and call `NANOPB_MCPP_ASSERT`;
 *  they then reach the zero value. There is no `value()`, which would need
 *  an exception.
 */
template <class T>
class optional
{
  public:
    using value_type = T;

    /** \brief Construct an absent value. */
    constexpr optional() noexcept = default;
    /** \brief Construct an absent value. */
    // NOLINTNEXTLINE(misc-explicit-constructor,cppcoreguidelines-explicit-constructor)
    constexpr optional(std::nullopt_t /*unused*/) noexcept {}
    /** \brief Construct a present value, a copy of `value`. */
    // NOLINTNEXTLINE(misc-explicit-constructor,cppcoreguidelines-explicit-constructor)
    constexpr optional(const T& value) noexcept
        : has_(true), value_(value)
    {}
    /** \brief Construct a present string from a string literal, checked at compile time. */
    template <std::size_t M>
        requires std::is_constructible_v<T, const char (&)[M]>
    // NOLINTNEXTLINE(misc-explicit-constructor,cppcoreguidelines-explicit-constructor)
    NANOPB_MCPP_CONSTEVAL optional(const char (&literal)[M]) noexcept
        : has_(true), value_(literal)
    {}

    /** \brief Return whether the value is present. */
    [[nodiscard]] constexpr bool has_value() const noexcept { return has_; }
    /** \brief Return whether the value is present. */
    constexpr explicit operator bool() const noexcept { return has_; }

    /** \brief Return the value; it must be present (asserted). */
    [[nodiscard]] constexpr T& operator*() noexcept NANOPB_MCPP_LIFETIMEBOUND
    {
        NANOPB_MCPP_ASSERT(has_);
        return value_;
    }
    /** \brief Return the value; it must be present (asserted). */
    [[nodiscard]] constexpr const T& operator*() const noexcept NANOPB_MCPP_LIFETIMEBOUND
    {
        NANOPB_MCPP_ASSERT(has_);
        return value_;
    }
    /** \brief Return the value; it must be present (asserted). */
    [[nodiscard]] constexpr T* operator->() noexcept NANOPB_MCPP_LIFETIMEBOUND
    {
        NANOPB_MCPP_ASSERT(has_);
        return &value_;
    }
    /** \brief Return the value; it must be present (asserted). */
    [[nodiscard]] constexpr const T* operator->() const noexcept NANOPB_MCPP_LIFETIMEBOUND
    {
        NANOPB_MCPP_ASSERT(has_);
        return &value_;
    }
    /** \brief Return the value if present, else `fallback`. */
    [[nodiscard]] constexpr T value_or(const T& fallback) const noexcept
    {
        return has_ ? value_ : fallback;
    }

    /** \brief Make the value present and zero, and return it. */
    constexpr T& emplace() noexcept NANOPB_MCPP_LIFETIMEBOUND
    {
        value_ = T();
        has_ = true;
        return value_;
    }
    /** \brief Make the value present as a copy of `value`, and return it. */
    constexpr T& emplace(const T& value) noexcept NANOPB_MCPP_LIFETIMEBOUND
    {
        value_ = value;
        has_ = true;
        return value_;
    }
    /** \brief Make the value absent and zero. */
    constexpr void reset() noexcept
    {
        has_ = false;
        value_ = T();
    }

    /** \brief Compare presence and, if both are present, the values. */
    friend constexpr bool operator==(const optional& a, const optional& b) noexcept
    {
        return a.has_ == b.has_ && (!a.has_ || a.value_ == b.value_);
    }
    /** \brief Return whether the value is present and equal to `b`. */
    friend constexpr bool operator==(const optional& a, const T& b) noexcept
    {
        return a.has_ && a.value_ == b;
    }
    /** \brief Return whether the value is absent. */
    friend constexpr bool operator==(const optional& a, std::nullopt_t /*unused*/) noexcept
    {
        return !a.has_;
    }

  private:
    friend struct mcpp_detail::access;
    bool has_{};
    T value_{};
};

namespace mcpp_detail
{

template <class T>
struct is_inplace_string : std::false_type
{};
template <std::size_t N>
struct is_inplace_string<inplace_string<N>> : std::true_type
{};

template <class T>
struct is_inplace_bytes : std::false_type
{};
template <std::size_t N>
struct is_inplace_bytes<inplace_bytes<N>> : std::true_type
{};

} // namespace mcpp_detail

} // namespace nanopb::inline mcpp_v1

#endif // NANOPB_MCPP_STORAGE_HPP
