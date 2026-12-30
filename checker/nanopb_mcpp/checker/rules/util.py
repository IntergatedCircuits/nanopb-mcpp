# SPDX-License-Identifier: Zlib
"""Share helpers between the built-in rules."""

from __future__ import annotations

import re

from nanopb_mcpp import model
from nanopb_mcpp.validate import fits

from ..config import Config


def resolved_sizes(schema: model.Schema) -> dict[str, int]:
    """Return the maximum encoded size of every message whose size is bounded."""
    known: dict[str, int] = {}
    pending = {
        name: m.max_encoded_size
        for name, m in schema.messages.items()
        if m.max_encoded_size is not None
    }
    progress = True
    while pending and progress:
        progress = False
        for name, size in list(pending.items()):
            value = size.upper_bound(known)
            if value is not None:
                known[name] = value
                del pending[name]
                progress = True
    return known


def smallest_bytes(lo: int, hi: int) -> int:
    signed = lo < 0
    return next(b for b in (8, 16, 32, 64) if fits(lo, hi, b, signed)) // 8


def enum_storage(e: model.EnumType, peer: str, config: Config) -> int:
    """Return the size in octets a peer stores `e` in, under the configured target."""
    if peer == "mcpp" and config.enum_size == "int":
        return 4
    if e.options.enum_intsize:
        return e.options.enum_intsize // 8
    if peer == "nanopb_c" and not config.short_enums:
        return max(4, smallest_bytes(e.min_value, e.max_value))
    return smallest_bytes(e.min_value, e.max_value)


def scalar_bits(ctype: str) -> int | None:
    """Return the width of a C integer type such as ``int16_t``, None for others."""
    m = re.fullmatch(r"u?int(\d+)_t", ctype)
    return int(m.group(1)) if m else None


def short(full_name: str, package: str) -> str:
    """Return `full_name` without `package`."""
    if package and full_name.startswith(package + "."):
        return full_name[len(package) + 1 :]
    return full_name
