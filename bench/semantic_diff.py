#!/usr/bin/env python3
# SPDX-License-Identifier: Zlib
"""Compare failed round trips of a QEMU log by content with Google's protobuf.

Usage: semantic_diff.py <pb2 dir> <module> <qemu.log>

Tells a message whose re-encoding differs only in byte order (same content)
from one whose content differs.
"""

from __future__ import annotations

import importlib
import re
import sys


def main(argv: list[str]) -> int:
    sys.path.insert(0, argv[1])
    mod = importlib.import_module(argv[2])
    with open(argv[3], encoding="utf-8", errors="replace") as f:
        lines = f.read().splitlines()
    for i, line in enumerate(lines):
        m = re.match(r"MSG (\S+) .*match=0", line)
        if not m or i + 2 >= len(lines) or not lines[i + 1].startswith("GOT"):
            continue
        name = m.group(1)
        got = bytes.fromhex(lines[i + 1][3:].replace(" ", ""))
        exp = bytes.fromhex(lines[i + 2][3:].replace(" ", ""))
        a, b = getattr(mod, name)(), getattr(mod, name)()
        a.ParseFromString(got)
        b.ParseFromString(exp)
        if a == b:
            kind = "same content, different bytes"
            if len(got) < len(exp):
                kind += f" ({len(exp) - len(got)} bytes shorter)"
            print(f"{name}: {kind}")
        else:
            diff = [f.name for f in b.DESCRIPTOR.fields if getattr(a, f.name) != getattr(b, f.name)]
            print(f"{name}: CONTENT DIFFERS in {diff}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
