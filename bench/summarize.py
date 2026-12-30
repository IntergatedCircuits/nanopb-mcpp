#!/usr/bin/env python3
# SPDX-License-Identifier: Zlib
"""Print the benchmark results as Markdown or reStructuredText tables.

Usage: summarize.py [--format md|rst] <results dir> [set ...]

Flash is the image's flash minus that of the image without a library and
with the same messages, so it holds the library alone: runtime, generated
code and tables, and the call sites. Fixed and per-message costs are a
least-squares fit over the message counts.
"""

from __future__ import annotations

import argparse
import os
import sys

from results import NAMES, Results


class Table:
    def __init__(self, fmt: str, title: str, header: list[str], right: list[bool]) -> None:
        self.fmt = fmt
        self.title = title
        self.header = header
        self.right = right
        self.rows: list[list[str]] = []

    def render(self) -> str:
        out: list[str] = []
        if self.fmt == "md":
            out.append(f"\n### {self.title}\n")
            out.append("| " + " | ".join(self.header) + " |")
            out.append("| " + " | ".join("---:" if r else "---" for r in self.right) + " |")
            out += ["| " + " | ".join(row) + " |" for row in self.rows]
        else:
            out.append(f"\n.. list-table:: {self.title}\n   :header-rows: 1\n")
            for row in [self.header, *self.rows]:
                out.append("   * - " + row[0])
                out += [f"     - {c}" for c in row[1:]]
        return "\n".join(out)


def summarize(res: Results, fmt: str) -> str:
    out: list[str] = []
    for v in res.errors:
        out.append(f"ERROR {v['lib']} n={v['n']}: {v['error'][:500]}")
    libs = res.libs()
    counts = [n for n in res.counts if n]
    t = Table(
        fmt,
        f"{res.name}: flash of the library (bytes, Cortex-M33, -Os)",
        ["Library", *(f"{n} msg" for n in counts), "Fixed (fit)", "Per message (fit)"],
        [False, *([True] * len(counts)), True, True],
    )
    for lib in libs:
        a, b = res.flash_fit(lib)
        t.rows.append(
            [NAMES[lib], *(str(res.flash(lib, n)) for n in counts), f"{a:.0f}", f"{b:.1f}"]
        )
    out.append(t.render())

    t = Table(
        fmt,
        f"{res.name}: RAM of the {res.nmax} message objects (bytes)",
        ["Library", "RAM"],
        [False, True],
    )
    for lib in libs:
        t.rows.append([NAMES[lib], str(res.ram(lib, res.nmax))])
    out.append(t.render())

    t = Table(
        fmt,
        f"{res.name}: per message (sizeof / decode instructions / encode instructions / "
        "decode stack / encode stack)",
        ["Message", "Vector", *(NAMES[lib] for lib in libs)],
        [False, True, *([False] * len(libs))],
    )
    totals = {lib: [0, 0] for lib in libs}
    for m in res.messages():
        cells: list[str] = []
        vec = "-"
        for lib in libs:
            r = res.run(lib)["messages"].get(m)
            if not r:
                cells.append("-")
                continue
            vec = str(r["vec"])
            ok = ""
            if not r["match"]:
                same = str(r.get("semantic", "")).startswith("same content")
                ok = " (same content, other bytes)" if same else " FAIL"
            insns = f"{r['dec_insns']} / {r['enc_insns']}"
            stack = f"{r['dec_stack']} / {r['enc_stack']}"
            cells.append(f"{r['obj']} / {insns} / {stack}{ok}")
            totals[lib][0] += r["dec_insns"]
            totals[lib][1] += r["enc_insns"]
        t.rows.append([m, vec, *cells])
    t.rows.append(
        ["Sum of instructions", "", *(f"dec {totals[x][0]} / enc {totals[x][1]}" for x in libs)]
    )
    out.append(t.render())

    t = Table(
        fmt,
        f"{res.name}: generated code",
        ["Library", "Generated files (KiB)", "Lines", "Compile time of the adapter (s)"],
        [False, True, True, True],
    )
    for lib in libs:
        g = res.data["generated"].get(lib)
        if g:
            ct = res.variants[(lib, res.nmax)]["adapter_compile_s"]
            t.rows.append([NAMES[lib], f"{g['bytes'] / 1024:.0f}", str(g["lines"]), f"{ct:.1f}"])
    out.append(t.render())
    return "\n".join(out) + "\n"


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    p.add_argument("--format", choices=["md", "rst"], default="md")
    p.add_argument("results", help="directory with <set>.json")
    p.add_argument("sets", nargs="*", default=["telemetry", "synthetic"])
    args = p.parse_args(argv)
    for name in args.sets:
        path = os.path.join(args.results, f"{name}.json")
        if os.path.exists(path):
            sys.stdout.write(summarize(Results.load(path, name), args.format))
    return 0


if __name__ == "__main__":
    sys.exit(main())
