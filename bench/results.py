# SPDX-License-Identifier: Zlib
"""Read the result files of ``run_bench.py`` for the summary and the budget check."""

from __future__ import annotations

import json
from dataclasses import dataclass
from typing import Any

NAMES = {
    "nanopb_c": "nanopb C",
    "mcpp": "nanopb-mcpp (enum_size=nanopb, order=declared)",
    "mcpp_int_enums": "nanopb-mcpp, enum_size=int",
    "mcpp_aligned": "nanopb-mcpp, order=aligned",
    "embeddedproto": "EmbeddedProto",
}


def fit(points: list[tuple[int, int]]) -> tuple[float, float]:
    """Return (intercept, slope) of a least-squares line through (n, y) points."""
    if len(points) == 1:
        return float(points[0][1]), 0.0
    n = len(points)
    sx = sum(p[0] for p in points)
    sy = sum(p[1] for p in points)
    sxx = sum(p[0] ** 2 for p in points)
    sxy = sum(p[0] * p[1] for p in points)
    slope = (n * sxy - sx * sy) / (n * sxx - sx * sx)
    return (sy - slope * sx) / n, slope


@dataclass
class Results:
    """Hold the results of one message set."""

    name: str
    data: dict[str, Any]

    @classmethod
    def load(cls, path: str, name: str) -> Results:
        with open(path, encoding="utf-8") as f:
            return cls(name, json.load(f))

    @property
    def variants(self) -> dict[tuple[str, int], dict[str, Any]]:
        return {(v["lib"], v["n"]): v for v in self.data["variants"]}

    @property
    def errors(self) -> list[dict[str, Any]]:
        return [v for v in self.data["variants"] if "error" in v]

    @property
    def counts(self) -> list[int]:
        return sorted({v["n"] for v in self.data["variants"]})

    @property
    def nmax(self) -> int:
        return self.counts[-1]

    def libs(self) -> list[str]:
        var = self.variants
        return [
            lib for lib in NAMES if (lib, self.nmax) in var and "error" not in var[(lib, self.nmax)]
        ]

    def flash(self, lib: str, n: int) -> int:
        """Return the flash of the library alone: image minus the null image."""
        var = self.variants
        return int(var[(lib, n)]["flash_total"] - var[("null", n)]["flash_total"])

    def ram(self, lib: str, n: int) -> int:
        var = self.variants
        return int(var[(lib, n)]["ram_total"] - var[("null", n)]["ram_total"])

    def flash_fit(self, lib: str) -> tuple[float, float]:
        return fit([(n, self.flash(lib, n)) for n in self.counts if n])

    def run(self, lib: str) -> dict[str, Any]:
        r: dict[str, Any] = self.variants[(lib, self.nmax)]["run"]
        return r

    def messages(self) -> list[str]:
        return list(self.run("nanopb_c")["messages"])
