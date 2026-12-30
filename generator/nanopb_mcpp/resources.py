# SPDX-License-Identifier: Zlib
"""Find the runtime sources, CMake files and shipped protos."""

from __future__ import annotations

from pathlib import Path


def root() -> Path | None:
    """Return the directory that holds ``CMakeLists.txt``, ``include/`` and ``cmake/``.

    In a wheel these are installed as ``nanopb_mcpp/_data``; in a source
    checkout they are at the top of the repository.
    """
    here = Path(__file__).resolve().parent
    for candidate in (here / "_data", here.parent.parent):
        if (candidate / "cmake" / "nanopb_mcpp-config.cmake").is_file():
            return candidate
    return None


def proto_dir() -> Path | None:
    r = root()
    return r / "proto" if r is not None else None
