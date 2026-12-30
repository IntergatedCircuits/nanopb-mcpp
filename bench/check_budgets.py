#!/usr/bin/env python3
# SPDX-License-Identifier: Zlib
"""Check the benchmark results against the performance budgets; exit 1 on a violation.

Usage: check_budgets.py <results dir> [set ...]

Budgets, each against nanopb C built from the same schema:

- Flash: the library's flash with all messages, and its per-message cost
  (the slope of the fit over the message counts), at most 5 % above.
- Instructions: per message, for decoding and for encoding, at most 5 %
  above, or at most ``ABS_INSNS`` instructions above for the smallest
  messages, where 5 % is less than the fixed cost of a call; and the sum
  over all messages at most 5 % above.
- RAM of the message objects with the default generator parameters at most
  5 % above. The RAM of other parameters depends on the schema
  (``enum_size=int`` widens every enum) and is reported, not budgeted.
- Every round trip reproduces the vector.
"""

from __future__ import annotations

import os
import sys

from results import NAMES, Results

REL = 0.05
PCT = f"{REL * 100:g} %"
#: Instructions a message may need above nanopb C regardless of its size.
ABS_INSNS = 32
#: Bytes the per-message flash may be above nanopb C's, for the noise of the fit.
ABS_FLASH_PER_MESSAGE = 2.0

#: Variant -> allowed RAM factor over nanopb C, or None when RAM is not budgeted.
RAM_FACTOR: dict[str, float | None] = {"mcpp": 1.0 + REL, "mcpp_int_enums": None}


def check(res: Results) -> list[str]:
    bad: list[str] = []
    if res.errors:
        return [f"{res.name}: {v['lib']} n={v['n']} failed to build or run" for v in res.errors]
    ref = "nanopb_c"
    nmax = res.nmax
    _, ref_slope = res.flash_fit(ref)
    for lib, factor in RAM_FACTOR.items():
        if lib not in res.libs():
            bad.append(f"{res.name}: {NAMES[lib]} missing")
            continue
        name = f"{res.name}: {NAMES[lib]}"
        f, fr = res.flash(lib, nmax), res.flash(ref, nmax)
        if f > fr * (1 + REL):
            bad.append(f"{name}: flash {f} > {fr} + {PCT} ({fr * (1 + REL):.0f})")
        _, slope = res.flash_fit(lib)
        if slope > ref_slope * (1 + REL) + ABS_FLASH_PER_MESSAGE:
            bad.append(f"{name}: flash per message {slope:.1f} > {ref_slope:.1f} + {PCT}")
        r, rr = res.ram(lib, nmax), res.ram(ref, nmax)
        if factor is not None and r > rr * factor:
            bad.append(f"{name}: RAM {r} > {rr * factor:.0f}")
        sums = {"dec": [0, 0], "enc": [0, 0]}
        for m in res.messages():
            got = res.run(lib)["messages"][m]
            exp = res.run(ref)["messages"][m]
            if not got["match"]:
                bad.append(f"{name}: {m} round trip fails")
            for k in ("dec", "enc"):
                g, e = got[f"{k}_insns"], exp[f"{k}_insns"]
                sums[k][0] += g
                sums[k][1] += e
                if g > max(e * (1 + REL), e + ABS_INSNS):
                    bad.append(f"{name}: {m} {k}ode {g} instructions > {e} + {PCT}")
        for k, (g, e) in sums.items():
            if g > e * (1 + REL):
                bad.append(f"{name}: sum of {k}ode instructions {g} > {e} + {PCT}")
    return bad


def main(argv: list[str]) -> int:
    if len(argv) < 2:
        sys.stderr.write(__doc__ or "")
        return 2
    sets = argv[2:] or ["telemetry", "synthetic"]
    bad: list[str] = []
    checked = 0
    for name in sets:
        path = os.path.join(argv[1], f"{name}.json")
        if not os.path.exists(path):
            continue
        checked += 1
        bad += check(Results.load(path, name))
    if not checked:
        print("no results found", file=sys.stderr)
        return 2
    for line in bad:
        print("BUDGET EXCEEDED " + line)
    if not bad:
        print(f"all budgets met ({checked} message sets)")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
