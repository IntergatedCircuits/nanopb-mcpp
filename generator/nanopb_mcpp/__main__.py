# SPDX-License-Identifier: Zlib
"""Report where the installed distribution keeps its runtime and CMake files.

``python -m nanopb_mcpp --cmake-dir`` prints the directory to pass to
CMake as ``nanopb_mcpp_DIR``, so that ``find_package(nanopb_mcpp)``
works without a separate download.
"""

from __future__ import annotations

import argparse
import sys

from . import __version__, resources


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m nanopb_mcpp", description=__doc__)
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--version", action="store_true", help="print the version")
    group.add_argument("--cmake-dir", action="store_true", help="print the CMake package directory")
    group.add_argument("--root-dir", action="store_true", help="print the source tree root")
    group.add_argument(
        "--include-dir", action="store_true", help="print the runtime include directory"
    )
    group.add_argument("--proto-dir", action="store_true", help="print the shipped proto directory")
    args = parser.parse_args(argv)
    if args.version:
        print(__version__)
        return 0
    root = resources.root()
    if root is None:
        sys.stderr.write("nanopb_mcpp: the runtime and CMake files are not installed\n")
        return 1
    if args.root_dir:
        print(root)
    elif args.cmake_dir:
        print(root / "cmake")
    elif args.include_dir:
        print(root / "include")
    else:
        print(root / "proto")
    return 0


if __name__ == "__main__":
    sys.exit(main())
