// SPDX-License-Identifier: Zlib
/** \file
 *  \brief Code that must not compile.
 *
 *  Each `NPBM_CASE_<name>` selects one use that the API rejects at compile
 *  time. The tests `behaviour.must_fail.<name>` build each case and check
 *  the compiler's message.
 */
#include <cstdint>
#include <ranges>
#include <sstream>

#include "behaviour/v1/behaviour.pb.hpp"

using behaviour::v1::Record;

int run(int runtime_value);

int run(int runtime_value)
{
#if defined(NPBM_CASE_string_literal_over_bound)
    Record r{.name = "12345678"};
#elif defined(NPBM_CASE_string_literal_with_nul)
    Record r{.name = "a\0b"};
#elif defined(NPBM_CASE_bytes_over_bound)
    Record r{.blob = {1, 2, 3, 4, 5}};
#elif defined(NPBM_CASE_repeated_over_bound)
    Record r{.values = {1, 2, 3, 4}};
#elif defined(NPBM_CASE_map_over_bound)
    Record r{.labels = {{"a", 1}, {"b", 2}, {"c", 3}}};
#elif defined(NPBM_CASE_map_repeated_key)
    Record r{.labels = {{"a", 1}, {"a", 2}}};
#elif defined(NPBM_CASE_map_key_over_bound)
    Record r{.labels = {{"12345678", 1}}};
#elif defined(NPBM_CASE_fixed_count_over_bound)
    Record r{.triple = {1, 2, 3, 4}};
#elif defined(NPBM_CASE_runtime_value_in_initializer)
    Record r{.values = {static_cast<std::uint32_t>(runtime_value)}};
#elif defined(NPBM_CASE_designators_out_of_order)
    Record r{.blob = {1}, .name = "a"};
#elif defined(NPBM_CASE_ignored_try_assign)
    Record r;
    r.name.try_assign("x");
#elif defined(NPBM_CASE_ignored_try_assign_range)
    Record r;
    const std::uint8_t octets[] = {1, 2};
    r.blob.try_assign_range(octets);
#elif defined(NPBM_CASE_single_pass_range)
    Record r;
    std::istringstream in("1 2");
    static_cast<void>(r.values.try_assign_range(std::views::istream<std::uint32_t>(in)));
#elif defined(NPBM_CASE_ignored_try_push_back)
    Record r;
    r.values.try_push_back(1);
#elif defined(NPBM_CASE_ignored_decode)
    Record r;
    const std::uint8_t wire[] = {0x08, 0x01};
    nanopb::decode(wire, r);
#elif defined(NPBM_CASE_narrowing_int_size)
    Record r;
    r.small = runtime_value;
#else
#error "no NPBM_CASE_<name> selected"
#endif
    return runtime_value + static_cast<int>(sizeof(r));
}
