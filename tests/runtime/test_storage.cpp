// SPDX-License-Identifier: Zlib
/** \file
 *  \brief Test the member types and the results of the runtime.
 *
 *  `NANOPB_MCPP_ASSERT` counts the violated preconditions here, so that the
 *  tests see both the assertion and the behaviour without it.
 */
#include <array>
#include <cstddef>
#include <cstdint>
#include <cstring>
#include <iterator>
#include <list>
#include <ranges>
#include <span>
#include <sstream>
#include <utility>
#include <forward_list>
#include <string_view>
#include <type_traits>

namespace npbm
{
/** \brief The number of violated preconditions seen so far. */
inline int assertions = 0;

/** \brief Compare with the operators of the runtime, not those of the test framework. */
template <class A, class B>
bool equal(const A& a, const B& b)
{
    return a == b;
}
} // namespace npbm
#define NANOPB_MCPP_ASSERT(cond) static_cast<void>((cond) || (++::npbm::assertions, false))

#include <nanopb_mcpp/runtime.hpp>

namespace npbm
{

/** \brief A message-like aggregate for containers of structs. */
struct Item
{
    std::int32_t id{};
    nanopb::inplace_string<3> tag{};
    friend constexpr bool operator==(const Item&, const Item&) noexcept = default;
};

} // namespace npbm

#include <boost/ut.hpp>

namespace
{

using namespace boost::ut;
using namespace std::string_view_literals;
using npbm::Item;

/** \brief Return the number of assertions that `f` triggers. */
template <class F>
int asserts(F&& f)
{
    const int before = npbm::assertions;
    f();
    return npbm::assertions - before;
}

// Every member type is trivially copyable and standard layout.
template <class T>
constexpr bool layout_ok = std::is_trivially_copyable_v<T> && std::is_standard_layout_v<T>;
static_assert(layout_ok<nanopb::inplace_string<4>>);
static_assert(layout_ok<nanopb::inplace_bytes<4>>);
static_assert(layout_ok<nanopb::inplace_vector<Item, 4>>);
static_assert(layout_ok<nanopb::optional<Item>>);
static_assert(layout_ok<nanopb::inplace_map<nanopb::inplace_string<4>, Item, 2>>);
static_assert(layout_ok<nanopb::result<std::size_t>> && layout_ok<nanopb::status>);

// The layouts nanopb expects.
static_assert(sizeof(nanopb::inplace_string<7>) == 8);
static_assert(sizeof(nanopb::inplace_bytes<6>) == (sizeof(pb_size_t) + 6 + alignof(pb_size_t) - 1) /
                                                      alignof(pb_size_t) * alignof(pb_size_t));
static_assert(nanopb::mcpp_detail::access::vector_items_offset<nanopb::inplace_bytes<6>>() ==
              offsetof(pb_bytes_array_t, bytes));
static_assert(nanopb::mcpp_detail::access::vector_items_size<nanopb::inplace_bytes<5>>() == 5,
              "the octets have no padding; the member has padding");
static_assert(sizeof(nanopb::inplace_bytes<5>) > sizeof(pb_size_t) + 5);
static_assert(nanopb::mcpp_detail::access::vector_items_size<nanopb::inplace_vector<Item, 3>>() ==
              3 * sizeof(Item));
static_assert(
    nanopb::mcpp_detail::access::optional_value_offset<nanopb::optional<std::int32_t>>() ==
    alignof(std::int32_t));
static_assert(nanopb::mcpp_detail::access::vector_items_offset<nanopb::inplace_vector<char, 3>>() ==
              sizeof(pb_size_t));

// Brace initialization takes constants and checks them at compile time.
constexpr nanopb::inplace_string<5> kName = "abcde";
static_assert(kName.size() == 5 && kName == "abcde"sv);
constexpr nanopb::inplace_bytes<3> kBlob = {1, 2, 3};
static_assert(kBlob.size() == 3 && kBlob.data()[2] == 3);
constexpr nanopb::inplace_vector<Item, 2> kItems = {{.id = 1, .tag = "a"}, {.id = 2}};
static_assert(kItems.size() == 2 && kItems[0].tag == "a"sv && kItems[1].id == 2);
constexpr nanopb::inplace_map<nanopb::inplace_string<3>, std::int32_t, 3> kMap = {{"a", 1},
                                                                                  {"b", 2}};
static_assert(kMap.size() == 2 && *kMap.find("b") == 2 && kMap.find("c") == nullptr);
constexpr nanopb::optional<nanopb::inplace_string<3>> kLabel = "abc";
static_assert(kLabel.has_value() && *kLabel == "abc"sv);
static_assert(*kLabel == "abc" && "abc" == *kLabel && *kLabel != "abd" && *kLabel == *kLabel);

// Every type works in constant expressions.
static_assert(
    []
    {
        nanopb::inplace_string<5> s;
        bool ok = s.try_assign("abc") && s.size() == 3 && s.view() == "abc";
        ok = ok && !s.try_assign("toolong") && s == "abc"sv;
        ok = ok && s.try_append("de") && !s.try_append("f") && s == "abcde"sv;
        s.clear();
        return ok && s.empty();
    }());
static_assert(
    []
    {
        nanopb::inplace_vector<std::int32_t, 2> v;
        bool ok = v.try_push_back(1) != nullptr && v.try_emplace_back(2) != nullptr;
        ok = ok && v.try_push_back(3) == nullptr && v.size() == 2 && v.back() == 2;
        v.pop_back();
        return ok && v.size() == 1 && v[0] == 1;
    }());
static_assert(
    []
    {
        nanopb::inplace_vector<std::int32_t, 3> v;
        constexpr std::array<std::int32_t, 2> two{4, 5};
        bool ok = v.try_assign_range(two) && v.size() == 2 && v[1] == 5;
        ok = ok && !v.try_assign(4, 0) && v.size() == 2;
        ok = ok && v.try_assign({7, 8, 9}) && v.back() == 9;
        ok = ok && v.try_resize(1) && v.try_resize(3, 6) && v[2] == 6;
        nanopb::inplace_string<4> s;
        ok = ok && s.try_assign_range(std::string_view("abc")) && s == "abc"sv;
        ok = ok && s.try_assign(2, 'x') && s == "xx"sv && s.try_resize(4, 'y') && s == "xxyy"sv;
        return ok && s.try_resize(1) && s == "x"sv;
    }());
static_assert(
    []
    {
        nanopb::inplace_map<std::int32_t, std::int32_t, 2> m;
        bool ok = m.try_insert_or_assign(1, 10) && m.try_insert_or_assign(1, 11);
        ok = ok && m.size() == 1 && *m.find(1) == 11;
        return ok && m.erase(1) == 1 && m.empty();
    }());

suite<"inplace_string"> strings = []
{
    using S = nanopb::inplace_string<7>;
    "bounds"_test = []
    {
        S s;
        expect(s.empty() && s.size() == 0_u && S::capacity() == 7_u && S::max_size() == 7_u);
        expect(s.try_assign("1234567"));
        expect(!s.try_assign("12345678")) << "one over the bound";
        expect(s == "1234567"sv) << "unchanged after a failure";
        expect(!s.try_append("8"));
        expect(s.size() == 7_u && s.c_str()[7] == '\0');
        expect(s.try_assign(""));
        expect(s.empty());
    };
    "embedded NUL is refused"_test = []
    {
        S s = "keep";
        expect(!s.try_assign("a\0b"sv)) << "would be cut at the NUL";
        expect(!s.try_append("\0"sv));
        expect(s == "keep"sv);
    };
    "views and comparisons"_test = []
    {
        const S s = "abc";
        std::string_view v = s;
        expect(v == "abc"sv && s.view() == v && s.length() == 3_u);
        expect(std::string_view(s.begin(), s.end()) == "abc"sv);
        expect(npbm::equal(s, nanopb::inplace_string<3>("abc")));
        expect(!npbm::equal(s, "abd"sv));
    };
    "aliasing source"_test = []
    {
        S s = "abcdef";
        expect(s.try_assign(s.view().substr(2)));
        expect(s == "cdef"sv);
        S t = "ab";
        expect(t.try_append(t.view()));
        expect(t == "abab"sv);
    };
    "try_assign_range and try_assign"_test = []
    {
        S s = "keep";
        expect(s.try_assign_range(std::string_view("abcdefg")) && s == "abcdefg"sv) << "fits";
        expect(!s.try_assign_range(std::string_view("abcdefgh")) && s == "abcdefg"sv) << "too long";
        expect(!s.try_assign_range("a\0b"sv) && s == "abcdefg"sv) << "embedded NUL";
        expect(s.try_assign_range(std::string_view()) && s.empty()) << "empty range";
        const std::forward_list<char> forward{'x', 'y'};
        expect(s.try_assign_range(forward) && s == "xy"sv) << "forward only";
        const std::forward_list<char> with_nul{'a', '\0'};
        expect(!s.try_assign_range(with_nul) && s == "xy"sv);
        std::istringstream in("pqr");
        auto counted = std::views::counted(std::istreambuf_iterator<char>(in), 3);
        expect(s.try_assign_range(counted) && s == "pqr"sv) << "sized, input only";
        expect(s.try_assign(forward.begin(), forward.end()) && s == "xy"sv) << "iterators";
        expect(s.try_assign(3, 'z') && s == "zzz"sv) << "n copies";
        expect(!s.try_assign(8, 'z') && !s.try_assign(2, '\0') && s == "zzz"sv);
        expect(s.try_assign(0, '\0') && s.empty());
        char c = 'k';
        expect(s.try_assign({c, c}) && s == "kk"sv) << "list of variables";
        expect(!s.try_assign({c, '\0'}) && s == "kk"sv);
        S t = "abcdef";
        expect(t.try_assign_range(std::string_view(t).substr(2)) && t == "cdef"sv) << "aliasing";
    };
    "try_resize"_test = []
    {
        S s = "abc";
        expect(s.try_resize(5, '.') && s == "abc.."sv) << "grows with a character";
        expect(!s.try_resize(6) && s == "abc.."sv) << "growing needs a character other than NUL";
        expect(!s.try_resize(8, '.'));
        expect(s.size() == 5_u) << "over the bound";
        expect(s.try_resize(2) && s == "ab"sv) << "shrinks";
        expect(s.try_resize(2) && s == "ab"sv) << "same size";
        expect(s.try_resize(0) && s.empty());
    };
    "writes through data() stay bounded"_test = []
    {
        S s;
        for (std::size_t i = 0; i < 8; ++i)
        {
            s.data()[i] = 'x';
        }
        expect(s.size() == 7_u) << "no terminator: size stops at the bound";
    };
};

// A bytes field and a repeated field of 8-bit integers have distinct types.
static_assert(!std::is_same_v<nanopb::inplace_bytes<4>, nanopb::inplace_vector<std::uint8_t, 4>>);
static_assert(std::is_same_v<nanopb::inplace_bytes<4>::value_type, std::uint8_t>);
static_assert(sizeof(nanopb::inplace_bytes<4>) == sizeof(nanopb::inplace_vector<std::uint8_t, 4>));
constexpr int kind(const nanopb::inplace_bytes<4>& /*unused*/)
{
    return 1;
}
constexpr int kind(const nanopb::inplace_vector<std::uint8_t, 4>& /*unused*/)
{
    return 2;
}
static_assert(kind(nanopb::inplace_bytes<4>{}) == 1 &&
              kind(nanopb::inplace_vector<std::uint8_t, 4>{}) == 2);

/** \brief A single-pass input range of unknown length, which no `try_assign_range()` takes. */
using single_pass = std::ranges::basic_istream_view<int, char>;
static_assert(!nanopb::compatible_range<single_pass, int>);
static_assert(nanopb::compatible_range<std::forward_list<int>&, int>);
static_assert(nanopb::compatible_range<std::span<const std::uint8_t>, std::uint8_t>);
static_assert(!nanopb::compatible_range<std::array<Item, 1>&, int>, "elements must convert");

suite<"inplace_bytes"> bytes = []
{
    using B = nanopb::inplace_bytes<4>;
    constexpr std::uint8_t five[] = {1, 2, 3, 4, 5};
    "bounds"_test = [&]
    {
        B b;
        expect(b.empty() && B::capacity() == 4_u);
        expect(b.try_assign_range(std::span(five).first(4)));
        expect(!b.try_assign_range(five)) << "one over the bound";
        expect(b.size() == 4_u && b[3] == 4_u) << "unchanged after a failure";
        b.clear();
        expect(b.empty());
    };
    "try_resize zero-fills"_test = [&]
    {
        B b = {7, 7};
        b.data()[2] = 9; // stale octet beyond the size
        expect(b.try_resize(4));
        constexpr std::array<std::uint8_t, 4> want{7, 7, 0, 0};
        expect(npbm::equal(b, std::span<const std::uint8_t>(want)));
        expect(!b.try_resize(5));
        expect(b.size() == 4_u);
        expect(b.try_resize(1));
        expect(b.size() == 1_u);
    };
    "views and comparisons"_test = [&]
    {
        const B b = {1, 2};
        std::span<const std::uint8_t> v = b;
        expect(v.size() == 2_u && v[1] == 2_u);
        expect(npbm::equal(b, nanopb::inplace_bytes<2>{1, 2}));
        expect(!npbm::equal(b, nanopb::inplace_bytes<2>{1, 3}));
        expect(npbm::equal(b, std::array<std::uint8_t, 2>{1, 2}));
        expect(std::distance(b.begin(), b.end()) == 2_i);
    };
    "aliasing source"_test = []
    {
        B b = {1, 2, 3, 4};
        expect(b.try_assign_range(std::span<const std::uint8_t>(b).subspan(1)));
        expect(npbm::equal(b, std::array<std::uint8_t, 3>{2, 3, 4}));
    };
};

suite<"inplace_vector"> vectors = []
{
    using V = nanopb::inplace_vector<Item, 3>;
    "bounds"_test = []
    {
        V v;
        expect(V::capacity() == 3_u && V::max_size() == 3_u && v.empty());
        Item* a = v.try_push_back(Item{.id = 1});
        Item* b = v.try_emplace_back();
        Item* c = v.try_emplace_back(3, nanopb::inplace_string<3>("c"));
        expect(a != nullptr && b != nullptr && c != nullptr);
        expect(b->id == 0_i && c->id == 3_i && c->tag == "c"sv) << "emplaced items";
        expect(v.try_push_back(Item{}) == nullptr && v.try_emplace_back() == nullptr) << "full";
        expect(v.size() == 3_u) << "unchanged after a failure";
    };
    "erase keeps the order"_test = []
    {
        V v = {{.id = 1}, {.id = 2}, {.id = 3}};
        auto it = v.erase(v.begin());
        expect(it == v.begin() && v.size() == 2_u && v[0].id == 2_i && v[1].id == 3_i);
        it = v.erase(v.begin(), v.end());
        expect(v.empty() && it == v.end());
    };
    "span and iteration"_test = []
    {
        nanopb::inplace_vector<std::uint32_t, 4> v = {1, 2, 3};
        std::span<std::uint32_t> s = v;
        s[0] = 10;
        std::uint32_t sum = 0;
        for (std::uint32_t x : v)
        {
            sum += x;
        }
        expect(sum == 15_u && v.front() == 10_u && v.data() == s.data());
    };
    "unchecked access is asserted"_test = []
    {
        V v;
        expect(asserts([&] { v.pop_back(); }) == 1_i);
        expect(v.empty()) << "pop_back on empty does nothing";
        expect(asserts([&] { static_cast<void>(v[0]); }) == 1_i);
        expect(asserts([&] { static_cast<void>(v.front()); }) == 1_i);
        expect(asserts([&] { static_cast<void>(v.back()); }) == 1_i);
        expect(asserts([&] { v.erase(v.end()); }) == 1_i);
        expect(v.empty());
        expect(v.try_emplace_back() != nullptr);
        expect(asserts([&] { static_cast<void>(v[0]); }) == 0_i);
        V other = {{.id = 9}};
        expect(asserts([&] { v.erase(other.begin()); }) == 1_i) << "iterator of another vector";
        expect(v.size() == 1_u);
    };
    "try_assign_range"_test = []
    {
        using U = nanopb::inplace_vector<std::uint32_t, 3>;
        U v = {9};
        const std::array<std::uint32_t, 3> fits{1, 2, 3};
        expect(v.try_assign_range(fits));
        expect(v.size() == 3_u && v[2] == 3_u) << "fits";
        const std::array<std::uint32_t, 4> four{4, 5, 6, 7};
        expect(!v.try_assign_range(four)) << "does not fit";
        expect(npbm::equal(v, std::span<const std::uint32_t>(fits))) << "unchanged after a failure";
        expect(v.try_assign_range(std::span<const std::uint32_t>()) && v.empty()) << "empty range";
        const std::forward_list<std::uint32_t> forward{5, 6};
        expect(v.try_assign_range(forward));
        expect(v.size() == 2_u && v[1] == 6_u) << "forward only";
        const std::forward_list<std::uint32_t> long_forward{1, 2, 3, 4};
        expect(!v.try_assign_range(long_forward));
        expect(v.size() == 2_u && v[0] == 5_u);
        const std::list<int> converts{-1, 8};
        expect(v.try_assign_range(converts));
        expect(v[1] == 8_u) << "elements that convert";
        expect(v.try_assign_range(four | std::views::take(3)));
        expect(v[0] == 4_u) << "a view";
        std::istringstream in("1 2");
        auto counted = std::views::counted(std::istream_iterator<std::uint32_t>(in), 2);
        expect(v.try_assign_range(counted));
        expect(v.size() == 2_u && v[1] == 2_u) << "sized, input only";
        V items;
        const std::array<Item, 2> two{Item{.id = 1, .tag = "a"}, Item{.id = 2}};
        expect(items.try_assign_range(two) && items[0].tag == "a"sv) << "structs";
    };
    "try_assign"_test = []
    {
        using U = nanopb::inplace_vector<std::uint32_t, 3>;
        U v = {1};
        const std::forward_list<std::uint32_t> forward{7, 8, 9};
        expect(v.try_assign(forward.begin(), forward.end()));
        expect(v.size() == 3_u && v[2] == 9_u);
        const std::array<std::uint32_t, 4> four{1, 2, 3, 4};
        expect(!v.try_assign(four.begin(), four.end()));
        expect(v[0] == 7_u) << "iterators, too many";
        expect(v.try_assign(four.begin(), four.begin()) && v.empty()) << "empty";
        expect(v.try_assign(2, 5U));
        expect(v.size() == 2_u && v[0] == 5_u && v[1] == 5_u) << "n copies";
        expect(!v.try_assign(4, 6U));
        expect(v.size() == 2_u && v[0] == 5_u) << "n copies, too many";
        expect(v.try_assign(0, 6U) && v.empty());
        std::uint32_t a = 1;
        std::uint32_t b = 2;
        expect(v.try_assign({a, b}));
        expect(v.size() == 2_u && v[1] == 2_u) << "list of variables";
        expect(!v.try_assign({a, b, a, b}));
        expect(v.size() == 2_u) << "list, too long";
        expect(v.try_assign({}) && v.empty()) << "empty list";
    };
    "try_resize"_test = []
    {
        V v = {{.id = 1}};
        v.data()[1] = Item{.id = 9, .tag = "x"}; // stale item beyond the size
        expect(v.try_resize(3));
        expect(v.size() == 3_u);
        expect(npbm::equal(v[1], Item{}) && npbm::equal(v[2], Item{})) << "value-initialized";
        expect(!v.try_resize(4));
        expect(v.size() == 3_u) << "over the bound";
        expect(v.try_resize(1));
        expect(v.size() == 1_u && v[0].id == 1_i) << "shrinks";
        expect(v.try_resize(2, Item{.id = 5}));
        expect(v[1].id == 5_i) << "copies of a value";
        expect(!v.try_resize(4, Item{.id = 6}));
        expect(v.size() == 2_u);
        expect(v.try_resize(0) && v.empty());
    };
    "comparison"_test = []
    {
        V a = {{.id = 1}};
        V b = {{.id = 1}};
        expect(npbm::equal(a, b));
        b[0].id = 2;
        expect(!npbm::equal(a, b));
        b.pop_back();
        expect(!npbm::equal(a, b));
    };
};

suite<"optional"> optionals = []
{
    "presence"_test = []
    {
        nanopb::optional<std::int32_t> o;
        expect(!o.has_value() && !o && npbm::equal(o, std::nullopt));
        o = 0;
        expect(o.has_value() && *o == 0_i) << "zero is present";
        o = -3;
        expect(npbm::equal(o, -3));
        expect(o.value_or(5) == -3_i);
        o.reset();
        expect(!o && o.value_or(5) == 5_i);
        o.emplace() = 4;
        expect(*o == 4_i);
        o = std::nullopt;
        expect(!o);
    };
    "submessages"_test = []
    {
        nanopb::optional<Item> o;
        o.emplace().id = 7;
        expect(o->id == 7_i);
        o = Item{.id = 8, .tag = "x"};
        expect(o->id == 8_i && o->tag == "x"sv);
        o.reset();
        expect(asserts([&] { static_cast<void>(o->id); }) == 1_i);
        expect(asserts([&] { static_cast<void>(*o); }) == 1_i);
        expect(o.value_or(Item{.id = 1}).id == 1_i);
    };
    "comparison"_test = []
    {
        nanopb::optional<std::int32_t> a;
        nanopb::optional<std::int32_t> b;
        expect(npbm::equal(a, b));
        a = 0;
        expect(!npbm::equal(a, b)) << "present zero differs from absent";
        b = 0;
        expect(npbm::equal(a, b));
    };
};

suite<"inplace_map"> maps = []
{
    using M = nanopb::inplace_map<nanopb::inplace_string<4>, std::int32_t, 2>;
    "lookup and insert"_test = []
    {
        M m;
        expect(m.find("a") == nullptr && !m.contains("a") && M::capacity() == 2_u);
        std::int32_t* a = m.try_emplace("a");
        expect(a != nullptr && *a == 0_i);
        *a = 5;
        expect(m.try_emplace("a") == a);
        expect(*a == 5_i) << "a present value is kept";
        expect(m.try_insert_or_assign("b", 6));
        expect(m.try_emplace("c") == nullptr) << "full";
        expect(!m.try_insert_or_assign("c", 1));
        expect(m.size() == 2_u && *m.find("b") == 6_i) << "unchanged after a failure";
        expect(m.try_insert_or_assign("b", 7));
        expect(*m.find("b") == 7_i) << "assign to a present key";
    };
    "keys over the bound or with NUL"_test = []
    {
        M m;
        expect(m.try_emplace("abcde") == nullptr);
        expect(m.try_emplace("a\0"sv) == nullptr);
        expect(!m.try_insert_or_assign("abcde", 1));
        expect(m.empty());
    };
    "string values"_test = []
    {
        nanopb::inplace_map<std::uint32_t, nanopb::inplace_string<3>, 2> m;
        expect(m.try_insert_or_assign(1U, "abc"sv));
        expect(!m.try_insert_or_assign(2U, "abcd"sv)) << "value over its bound";
        expect(!m.contains(2U)) << "no entry left behind";
        expect(!m.try_insert_or_assign(1U, "xyzw"sv));
        expect(*m.find(1U) == "abc"sv) << "the old value stays";
    };
    "erase keeps the order"_test = []
    {
        nanopb::inplace_map<std::int32_t, std::int32_t, 3> m = {{1, 10}, {2, 20}, {3, 30}};
        expect(m.erase(2) == 1_u);
        expect(m.erase(2) == 0_u);
        expect(m.begin()->key() == 1_i && (m.begin() + 1)->key() == 3_i);
        auto it = m.erase(m.begin());
        expect(it->key() == 3_i && m.size() == 1_u);
        expect(asserts([&] { m.erase(m.end()); }) == 1_i);
        expect(m.size() == 1_u);
    };
    "iteration with constant keys"_test = []
    {
        M m = {{"a", 1}, {"b", 2}};
        std::int32_t sum = 0;
        for (auto& [key, value] : m)
        {
            static_assert(std::is_const_v<std::remove_reference_t<decltype(key)>>);
            value *= 10;
            sum += static_cast<std::int32_t>(key.size());
        }
        for (const auto& entry : m)
        {
            sum += entry.value();
        }
        expect(sum == 32_i);
    };
    "keep the last entry of each key"_test = []
    {
        // nanopb's decoder appends the entries as they come, so a key can occur
        // twice; decode() then keeps the last one.
        using Map = nanopb::inplace_map<std::int32_t, std::int32_t, 4>;
        using Entry = Map::value_type;
        struct Raw
        {
            pb_size_t count;
            Entry items[4];
        };
        static_assert(sizeof(Raw) == sizeof(Map) &&
                      offsetof(Raw, items) == nanopb::mcpp_detail::access::map_items_offset<Map>());
        const Map first = {{1, 10}, {2, 20}};
        const Map again = {{1, 11}};
        Raw raw{};
        raw.items[0] = *first.begin();
        raw.items[1] = *(first.begin() + 1);
        raw.items[2] = *again.begin();
        raw.count = 3;
        Map m;
        std::memcpy(static_cast<void*>(&m), &raw, sizeof(m));
        expect(m.size() == 3_u);
        nanopb::mcpp_detail::access::keep_last_of_each_key(m);
        expect(m.size() == 2_u);
        expect(*m.find(1) == 11_i) << "the last value wins";
        expect(m.begin()->key() == 2_i) << "in the order of the kept entries";
    };
    "comparison ignores the order"_test = []
    {
        M a = {{"a", 1}, {"b", 2}};
        M b = {{"b", 2}, {"a", 1}};
        expect(npbm::equal(a, b));
        *b.find("a") = 3;
        expect(!npbm::equal(a, b));
    };
};

suite<"results"> results = []
{
    "status"_test = []
    {
        nanopb::status ok;
        expect(ok.has_value() && static_cast<bool>(ok));
        nanopb::status bad = nanopb::error("stream full");
        expect(!bad && bad.error().message() == "stream full"sv);
        expect(asserts([&] { static_cast<void>(ok.error()); }) == 1_i);
    };
    "result"_test = []
    {
        nanopb::result<std::size_t> r = std::size_t{3};
        expect(r.has_value() && *r == 3_u && r.value_or(9) == 3_u);
        nanopb::result<std::size_t> e = nanopb::error("x");
        expect(!e && e.value_or(9) == 9_u && e.error().message() == "x"sv);
        expect(asserts([&] { static_cast<void>(*e); }) == 1_i);
        expect(asserts([&] { static_cast<void>(r.error()); }) == 1_i);
        expect(nanopb::error(nullptr).message() == "(no message)"sv);
    };
};

} // namespace

int main()
{
    return static_cast<int>(boost::ut::cfg<>.run());
}
