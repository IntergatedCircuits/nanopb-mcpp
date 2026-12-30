#!/usr/bin/env python3
# SPDX-License-Identifier: Zlib
"""Check the licence lines of the source files.

Every source file (``SOURCES``) carries an ``SPDX-License-Identifier: Zlib``
line within its first 20 lines, except the generated golden output and empty
files. Documentation, data and the configuration of tools need none. No file
names a copyright holder: an SPDX file copyright tag is an error everywhere.

Usage: check_spdx.py [file...]   (default: all files git tracks or would add)
"""

from __future__ import annotations

import fnmatch
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
# file names of source code: C, C++, Python, shell, schemas with their bounds, build scripts
SOURCES = [
    "*.c",
    "*.h",
    "*.cpp",
    "*.hpp",
    "*.py",
    "*.sh",
    "*.proto",
    "*.options",
    "CMakeLists.txt",
    "*.cmake",
    "*.cmake.in",
    "Kconfig",
]
GENERATED = "tests/golden/expected/"  # compared byte for byte
LICENSE_TAG = "SPDX-License-" + "Identifier: Zlib"  # split so this file's own check stays exact
COPYRIGHT_TAG = "SPDX-File" + "CopyrightText"
# the tag as a file uses it: at the start of a line, after comment characters
COPYRIGHT_LINE = re.compile(r"^[^\w`]*" + COPYRIGHT_TAG + r"\s*:", re.MULTILINE)
HEAD_LINES = 20


def is_source(rel: str) -> bool:
    name = rel.rpartition("/")[2]
    return not rel.startswith(GENERATED) and any(fnmatch.fnmatch(name, p) for p in SOURCES)


def tracked() -> list[str]:
    # tracked files plus new files that are not ignored
    out = subprocess.run(
        ["git", "ls-files", "-z", "--cached", "--others", "--exclude-standard"],
        cwd=ROOT,
        check=True,
        capture_output=True,
    ).stdout.decode()
    return sorted({p for p in out.split("\0") if p and (ROOT / p).is_file()})


def main(argv: list[str]) -> int:
    files = argv or tracked()
    errors = 0
    for name in files:
        path = Path(name)
        rel = path.resolve().relative_to(ROOT).as_posix() if path.is_absolute() else name
        try:
            text = (ROOT / rel).read_text(encoding="utf-8")
        except UnicodeDecodeError:
            text = None
        if text is not None and COPYRIGHT_LINE.search(text):
            print(f"{rel}: contains {COPYRIGHT_TAG}; files name no copyright holder")
            errors += 1
        if text == "" or not is_source(rel):
            continue
        if text is None:
            print(f"{rel}: not UTF-8")
            errors += 1
        elif LICENSE_TAG not in "\n".join(text.splitlines()[:HEAD_LINES]):
            print(f"{rel}: no '{LICENSE_TAG}' line in its first {HEAD_LINES} lines")
            errors += 1
    if errors:
        print(f"{errors} file(s) fail the licence check", file=sys.stderr)
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
