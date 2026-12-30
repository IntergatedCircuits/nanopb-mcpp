# SPDX-License-Identifier: Zlib
"""Describe the findings of the rule checker."""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum


class Severity(Enum):
    """Weight of a finding; `OFF` disables a rule."""

    ERROR = "error"
    WARNING = "warning"
    NOTE = "note"
    OFF = "off"

    @classmethod
    def parse(cls, text: str) -> Severity:
        try:
            return cls(str(text).lower())
        except ValueError:
            allowed = ", ".join(s.value for s in cls)
            raise ValueError(f"unknown severity '{text}'; use one of {allowed}") from None


class Category(Enum):
    """Kind of problem a rule looks for."""

    WIRE = "wire"  # decoding by peers of another revision
    NANOPB = "nanopb"  # storage and decoder limits of nanopb peers
    SOURCE = "source"  # code using the generated API


class Mode(Enum):
    """Whether a rule checks one revision or compares two."""

    LINT = "lint"
    BREAKING = "breaking"


@dataclass(frozen=True)
class Finding:
    """Report one problem: the rule, where it is, what is wrong and how to fix it.

    `file` is the path of the file as the user knows it (relative to the
    working directory when possible); `line` and `column` count from 1, 0
    when unknown.
    """

    rule: str
    file: str
    line: int
    element: str
    reason: str
    fix: str
    column: int = 0
    severity: Severity = Severity.ERROR
    category: Category = Category.SOURCE
    extra: dict[str, str] = field(default_factory=dict, compare=False, hash=False)

    @property
    def location(self) -> str:
        return f"{self.file}:{self.line}" if self.line else self.file

    @property
    def message(self) -> str:
        """Return the reason and the fix as one text."""
        reason = self.reason.rstrip()
        if reason and reason[-1] not in ".!?":
            reason += "."
        return f"{reason} {self.fix}".strip() if self.fix else reason

    def sort_key(self) -> tuple[str, int, int, str, str]:
        return (self.file, self.line, self.column, self.rule, self.reason)
