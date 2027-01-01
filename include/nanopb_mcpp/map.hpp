// SPDX-License-Identifier: Zlib
/** \file
 *  \brief Provide the member type of map fields.
 *
 *  nanopb stores a map as a repeated field of entry messages with a key and
 *  a value field. `nanopb::inplace_map` keeps that layout and offers lookup
 *  by key. It holds one entry per key: a decoded map keeps the last value of
 *  a key that occurs more than once on the wire, as protobuf specifies.
 *  Repeated keys are removed only after the field is decoded, so every
 *  entry on the wire, repeats included, must fit the bound (`max_count`):
 *  past it, decoding fails with "array overflow" even when the distinct
 *  keys would fit, as it does in plain nanopb.
 *  Lookup is linear in the number of entries, which the bound keeps small.
 *  The entries keep the order in which they were inserted or decoded.
 */
#ifndef NANOPB_MCPP_MAP_HPP
#define NANOPB_MCPP_MAP_HPP

#include <cstddef>
#include <span>
#include <utility>
#include <initializer_list>
#include <string_view>
#include <type_traits>

#include <nanopb_mcpp/config.hpp>
#include <nanopb_mcpp/storage.hpp>
#include <pb.h>

namespace nanopb::inline mcpp_v1
{

template <class K, class V, std::size_t N>
class inplace_map;

/** \brief Hold one entry of an `inplace_map`: a key and its value.
 *
 *  The key cannot be changed through the entry. An entry also binds to
 *  `auto& [key, value]`, with a constant key.
 */
template <class K, class V>
class map_entry
{
  public:
    /** \brief Return the key. */
    [[nodiscard]] constexpr const K& key() const noexcept NANOPB_MCPP_LIFETIMEBOUND { return key_; }
    /** \brief Return the value. */
    [[nodiscard]] constexpr V& value() noexcept NANOPB_MCPP_LIFETIMEBOUND { return value_; }
    /** \brief Return the value. */
    [[nodiscard]] constexpr const V& value() const noexcept NANOPB_MCPP_LIFETIMEBOUND
    {
        return value_;
    }

    /** \brief Return the key (`I` = 0) or the value (`I` = 1), for structured bindings. */
    template <std::size_t I>
    [[nodiscard]] constexpr std::conditional_t<I == 0, const K&, V&> get() noexcept
    {
        static_assert(I < 2);
        if constexpr (I == 0)
        {
            return key_;
        }
        else
        {
            return value_;
        }
    }
    /** \brief Return the key (`I` = 0) or the value (`I` = 1), for structured bindings. */
    template <std::size_t I>
    [[nodiscard]] constexpr std::conditional_t<I == 0, const K&, const V&> get() const noexcept
    {
        static_assert(I < 2);
        if constexpr (I == 0)
        {
            return key_;
        }
        else
        {
            return value_;
        }
    }

  private:
    friend struct mcpp_detail::access;
    template <class, class, std::size_t>
    friend class inplace_map;
    K key_{};
    V value_{};
};

/** \brief Hold at most `N` entries of keys `K` and values `V`, one per key.
 *
 *  A string key (`inplace_string`) is looked up as `std::string_view`. The
 *  fallible operations are `try_emplace()` and `try_insert_or_assign()`;
 *  they fail when the map is full or the key or value exceeds its bound,
 *  and then leave the map unchanged. A brace-enclosed list of
 *  `{key, value}` constants initializes the map at compile time and fails
 *  to compile when it has more than `N` entries or repeats a key.
 *
 *  The entries are an `inplace_vector` of `map_entry` objects, the layout
 *  nanopb gives a map. `erase()` moves the following entries forward, so
 *  pointers to them and iterators after the erased entry are invalidated.
 */
template <class K, class V, std::size_t N>
class inplace_map
{
  public:
    using key_type = K;
    using mapped_type = V;
    using value_type = map_entry<K, V>;
    /** \brief Type of the key in lookups: `std::string_view` for string keys, else `K`. */
    using lookup_type =
        std::conditional_t<mcpp_detail::is_inplace_string<K>::value, std::string_view, K>;
    using size_type = std::size_t;
    using iterator = value_type*;
    using const_iterator = const value_type*;

    /** \brief One entry of a constant initializer. */
    struct init_entry
    {
        K key;
        V value;
    };

    /** \brief Construct an empty map. */
    constexpr inplace_map() noexcept = default;

    /** \brief Construct the map from constant entries, checked at compile time.
     *
     *  More than `N` entries, or a key given twice, fail the constant
     *  evaluation.
     */
    // NOLINTNEXTLINE(misc-explicit-constructor,cppcoreguidelines-explicit-constructor)
    NANOPB_MCPP_CONSTEVAL inplace_map(std::initializer_list<init_entry> init) noexcept
    {
        if (init.size() > N)
        {
            mcpp_detail::initializer_exceeds_bound();
        }
        for (const init_entry& item : init)
        {
            if (find(lookup(item.key)) != nullptr)
            {
                mcpp_detail::initializer_repeats_key();
            }
            value_type* entry = entries_.try_emplace_back();
            entry->key_ = item.key;
            entry->value_ = item.value;
        }
    }

    /** \brief Return `N`, the largest number of entries the map holds. */
    [[nodiscard]] static constexpr size_type capacity() noexcept { return N; }
    /** \brief Return `N`, the largest number of entries the map holds. */
    [[nodiscard]] static constexpr size_type max_size() noexcept { return N; }
    /** \brief Return the number of entries held. */
    [[nodiscard]] constexpr size_type size() const noexcept { return entries_.size(); }
    /** \brief Return whether the map holds no entries. */
    [[nodiscard]] constexpr bool empty() const noexcept { return entries_.empty(); }

    [[nodiscard]] constexpr iterator begin() noexcept NANOPB_MCPP_LIFETIMEBOUND
    {
        return entries_.begin();
    }
    [[nodiscard]] constexpr iterator end() noexcept NANOPB_MCPP_LIFETIMEBOUND
    {
        return entries_.end();
    }
    [[nodiscard]] constexpr const_iterator begin() const noexcept NANOPB_MCPP_LIFETIMEBOUND
    {
        return entries_.begin();
    }
    [[nodiscard]] constexpr const_iterator end() const noexcept NANOPB_MCPP_LIFETIMEBOUND
    {
        return entries_.end();
    }

    /** \brief Return the value of `key`, or `nullptr` if the map does not hold it. */
    [[nodiscard]] constexpr V* find(const lookup_type& key) noexcept NANOPB_MCPP_LIFETIMEBOUND
    {
        value_type* found = entry_of(key);
        return found != nullptr ? &found->value_ : nullptr;
    }
    /** \brief Return the value of `key`, or `nullptr` if the map does not hold it. */
    [[nodiscard]] constexpr const V*
    find(const lookup_type& key) const noexcept NANOPB_MCPP_LIFETIMEBOUND
    {
        const value_type* found = entry_of(key);
        return found != nullptr ? &found->value_ : nullptr;
    }
    /** \brief Return whether the map holds `key`. */
    [[nodiscard]] constexpr bool contains(const lookup_type& key) const noexcept
    {
        return entry_of(key) != nullptr;
    }

    /** \brief Return the value of `key`, inserting `key` with a zero value if absent.
     *
     *  A value already present is kept, as `std::map::try_emplace()` does.
     *
     *  \return The value, or `nullptr` if `key` is absent and the map is full,
     *          or a string key is longer than its bound or holds a NUL
     *          character; the map is then unchanged.
     */
    [[nodiscard]] constexpr V*
    try_emplace(const lookup_type& key) noexcept NANOPB_MCPP_LIFETIMEBOUND
    {
        if (value_type* found = entry_of(key))
        {
            return &found->value_;
        }
        K stored{};
        if constexpr (mcpp_detail::is_inplace_string<K>::value)
        {
            if (!stored.try_assign(key))
            {
                return nullptr;
            }
        }
        else
        {
            stored = key;
        }
        value_type* entry = entries_.try_emplace_back();
        if (entry == nullptr)
        {
            return nullptr;
        }
        entry->key_ = stored;
        return &entry->value_;
    }

    /** \brief Set the value of `key` to `value`, inserting `key` if absent.
     *
     *  An `inplace_string` value is set with its `try_assign()`, so it may be
     *  given as anything that accepts, such as a `std::string_view`; an
     *  `inplace_bytes` value with its `try_assign_range()`, so it may be given
     *  as any range of octets, such as a `std::span<const std::uint8_t>`;
     *  other values are assigned.
     *
     *  \return `false` if `key` is absent and the map is full, or the key or
     *          the value exceeds its bound; the map is then unchanged.
     */
    template <class U>
    [[nodiscard]] constexpr bool try_insert_or_assign(const lookup_type& key,
                                                      const U& value) noexcept
    {
        V stored{};
        if constexpr (requires(V& v) { v.try_assign(value); })
        {
            if (!stored.try_assign(value))
            {
                return false;
            }
        }
        else if constexpr (requires(V& v) { v.try_assign_range(value); })
        {
            if (!stored.try_assign_range(value))
            {
                return false;
            }
        }
        else
        {
            stored = value;
        }
        V* slot = try_emplace(key);
        if (slot == nullptr)
        {
            return false;
        }
        *slot = stored;
        return true;
    }

    /** \brief Remove the entry of `key`.
     *
     *  \return The number of entries removed: 0 or 1.
     */
    constexpr size_type erase(const lookup_type& key) noexcept
    {
        const value_type* found = entry_of(key);
        if (found == nullptr)
        {
            return 0;
        }
        entries_.erase(found);
        return 1;
    }

    /** \brief Remove the entry at `pos`, which must point to an entry (asserted).
     *
     *  Otherwise nothing is removed.
     *
     *  \return An iterator to the entry that followed the removed one.
     */
    constexpr iterator erase(const_iterator pos) noexcept
    {
        const bool valid = pos >= begin() && pos < end();
        NANOPB_MCPP_ASSERT(valid);
        if (!valid)
        {
            return end();
        }
        return entries_.erase(pos);
    }

    /** \brief Remove all entries. */
    constexpr void clear() noexcept { entries_.clear(); }

    /** \brief Return whether both maps hold the same keys with equal values, in any order. */
    friend constexpr bool operator==(const inplace_map& a, const inplace_map& b) noexcept
    {
        if (a.size() != b.size())
        {
            return false;
        }
        for (const value_type& item : a.entries_)
        {
            const V* other = b.find(lookup(item.key()));
            if (other == nullptr || !(*other == item.value()))
            {
                return false;
            }
        }
        return true;
    }

  private:
    friend struct mcpp_detail::access;

    static constexpr lookup_type lookup(const K& key) noexcept
    {
        if constexpr (mcpp_detail::is_inplace_string<K>::value)
        {
            return key.view();
        }
        else
        {
            return key;
        }
    }

    constexpr value_type* entry_of(const lookup_type& key) noexcept
    {
        for (value_type& item : entries_)
        {
            if (lookup(item.key_) == key)
            {
                return &item;
            }
        }
        return nullptr;
    }
    constexpr const value_type* entry_of(const lookup_type& key) const noexcept
    {
        for (const value_type& item : entries_)
        {
            if (lookup(item.key_) == key)
            {
                return &item;
            }
        }
        return nullptr;
    }

    /** \brief Keep the last entry of each key, in the order of those entries. */
    constexpr void keep_last_of_each_key() noexcept
    {
        value_type* const items = entries_.data();
        const size_type count = entries_.size();
        size_type out = 0;
        for (size_type i = 0; i < count; ++i)
        {
            bool is_repeated = false;
            for (size_type j = i + 1; j < count && !is_repeated; ++j)
            {
                is_repeated = lookup(items[j].key_) == lookup(items[i].key_);
            }
            if (!is_repeated)
            {
                if (out != i)
                {
                    items[out] = items[i];
                }
                ++out;
            }
        }
        entries_.erase(items + out, items + count);
    }

    inplace_vector<value_type, N> entries_{};
};

} // namespace nanopb::inline mcpp_v1

// The standard allows these specializations for own types.
// NOLINTBEGIN(bugprone-std-namespace-modification,cert-dcl58-cpp)
/** \brief Make `nanopb::map_entry` usable with structured bindings. */
template <class K, class V>
struct std::tuple_size<nanopb::map_entry<K, V>> : std::integral_constant<std::size_t, 2>
{};
/** \brief Name the key type of `nanopb::map_entry`, constant, for structured bindings. */
template <class K, class V>
struct std::tuple_element<0, nanopb::map_entry<K, V>>
{
    using type = const K;
};
/** \brief Name the value type of `nanopb::map_entry`, for structured bindings. */
template <class K, class V>
struct std::tuple_element<1, nanopb::map_entry<K, V>>
{
    using type = V;
};
// NOLINTEND(bugprone-std-namespace-modification,cert-dcl58-cpp)

#endif // NANOPB_MCPP_MAP_HPP
