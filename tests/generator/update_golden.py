#!/usr/bin/env python3
# SPDX-License-Identifier: Zlib
"""Regenerate the expected output of the golden tests.

Run it after a change of the generator, and review the diff of
tests/golden/expected/ in the pull request: every change of generated code is
visible there.
"""

from __future__ import annotations

import shutil
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from support import CASES, EXPECTED


def main() -> int:
    if EXPECTED.exists():
        shutil.rmtree(EXPECTED)
    count = 0
    for case in CASES:
        if not case.supported():
            sys.exit(f"{case.name}: this nanopb lacks {case.needs_options}; use a newer one")
        for enum_size in case.enum_sizes:
            for name, content in case.run(enum_size).items():
                path = EXPECTED / case.name / enum_size / name
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_text(content, encoding="utf-8", newline="\n")
                count += 1
    print(f"wrote {count} files to {EXPECTED}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
