#!/usr/bin/env python3
# SPDX-License-Identifier: Zlib
"""Compare the ROM and RAM use of two twister runs and fail on growth.

Usage: compare_footprint.py <base twister.json> <head twister.json>
       [--max-growth-bytes N] [--max-growth-percent P] [--markdown FILE]

Twister must run with --enable-size-report. A build fails the check when
its ROM or RAM grows by more than both limits; a build missing from the
base run is reported but does not fail.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path


def load(path: Path) -> dict[tuple[str, str], tuple[int, int]]:
    """Return (ROM, RAM) per (platform, test name) from a twister.json."""
    data = json.loads(path.read_text(encoding="utf-8"))
    out: dict[tuple[str, str], tuple[int, int]] = {}
    for suite in data.get("testsuites", []):
        rom, ram = suite.get("used_rom"), suite.get("used_ram")
        if rom is None or ram is None:
            continue
        out[(suite["platform"], suite["name"])] = (int(rom), int(ram))
    return out


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("base", type=Path)
    parser.add_argument("head", type=Path)
    parser.add_argument("--max-growth-bytes", type=int, default=64)
    parser.add_argument("--max-growth-percent", type=float, default=1.0)
    parser.add_argument("--markdown", type=Path, help="append a table to this file")
    args = parser.parse_args(argv)

    base, head = load(args.base), load(args.head)
    rows = ["| Build | ROM | ΔROM | RAM | ΔRAM | |", "| --- | ---: | ---: | ---: | ---: | --- |"]
    failed = False
    for key in sorted(head):
        rom, ram = head[key]
        if key not in base:
            rows.append(f"| {key[1]} on {key[0]} | {rom} | new | {ram} | new | |")
            continue
        brom, bram = base[key]
        verdict = ""
        for now, before in ((rom, brom), (ram, bram)):
            growth = now - before
            if growth > args.max_growth_bytes and growth > before * args.max_growth_percent / 100:
                verdict = "grew beyond the limit"
                failed = True
        name = f"{key[1]} on {key[0]}"
        rows.append(f"| {name} | {rom} | {rom - brom:+d} | {ram} | {ram - bram:+d} | {verdict} |")
    table = "\n".join(rows) + "\n"
    print(table)
    if args.markdown:
        with args.markdown.open("a", encoding="utf-8") as fh:
            fh.write("## Footprint against the base branch\n\n" + table)
    if failed:
        print(
            f"footprint grew by more than {args.max_growth_bytes} bytes and "
            f"{args.max_growth_percent} %",
            file=sys.stderr,
        )
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
