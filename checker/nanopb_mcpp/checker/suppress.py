# SPDX-License-Identifier: Zlib
"""Find suppression comments in proto and options files.

A suppression is a comment ``// nanopb-mcpp-check: ignore RULE_ID reason``
(``#`` also works in options files). Several rule IDs are separated by
commas. On a line of its own it applies to the next line that is not blank
or a comment; after code it applies to its own line.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

_PATTERN = re.compile(
    r"(?://|#)\s*nanopb-mcpp-check:\s*ignore\s+(?P<rules>[A-Za-z0-9_*]+(?:\s*,\s*[A-Za-z0-9_*]+)*)"
    r"(?P<reason>[^\n]*)"
)


@dataclass(frozen=True)
class Suppression:
    """Hold one suppression comment."""

    file: str
    line: int  # the line of the comment
    target: int  # the line it applies to
    rules: tuple[str, ...]
    reason: str


def _is_comment_or_blank(line: str) -> bool:
    s = line.strip()
    return not s or s.startswith(("//", "#", "/*", "*"))


def scan(file: str, text: str) -> list[Suppression]:
    """Return the suppressions of a file's `text`."""
    lines = text.splitlines()
    out = []
    for i, line in enumerate(lines):
        m = _PATTERN.search(line)
        if not m:
            continue
        before = line[: m.start()].strip()
        target = i + 1
        if not before:
            j = i + 1
            while j < len(lines) and _is_comment_or_blank(lines[j]):
                j += 1
            target = j + 1
        rules = tuple(r.strip() for r in m.group("rules").split(","))
        reason = m.group("reason").strip().removesuffix("*/").strip()
        out.append(Suppression(file, i + 1, target, rules, reason))
    return out
