// SPDX-License-Identifier: Zlib
/** \file
 *  \brief Count the violated preconditions of the runtime, for the behaviour suite.
 *
 *  Named by `NANOPB_MCPP_CONFIG_HEADER` for every source of the suite, the
 *  generated ones included.
 */
#ifndef NPBM_BEHAVIOUR_ASSERT_HOOK_HPP
#define NPBM_BEHAVIOUR_ASSERT_HOOK_HPP

namespace npbm
{
/** \brief The number of violated preconditions seen so far. */
inline int assertions = 0;
} // namespace npbm

#define NANOPB_MCPP_ASSERT(cond) static_cast<void>((cond) || (++::npbm::assertions, false))

#endif // NPBM_BEHAVIOUR_ASSERT_HOOK_HPP
