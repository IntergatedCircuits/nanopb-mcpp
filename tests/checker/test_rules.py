# SPDX-License-Identifier: Zlib
"""Run every rule fixture and compare the findings with the expected ones.

Each directory ``fixtures/<RULE>/<case>/`` holds ``candidate/``, for breaking
rules also ``baseline/``, optionally ``config.yaml``, and ``expected.txt``, the
text output. The checker runs in ``candidate/`` with ``-I .``. Rewrite the
expected outputs with ``UPDATE_CHECKER_EXPECTED=1 pytest tests/checker``.
"""

from __future__ import annotations

import os
from pathlib import Path

import pytest

from nanopb_mcpp.adapter import Nanopb
from nanopb_mcpp.checker.findings import Mode
from nanopb_mcpp.checker.rules import all_rules

from .conftest import FIXTURES, UPDATE, run

CASES = sorted(p for p in FIXTURES.glob("*/*") if p.is_dir())
RULES = {r.id: r for r in all_rules()}


def case_args(case: Path) -> list[str]:
    rule = RULES[case.parent.name]
    args = [rule.mode.value]
    if rule.mode is Mode.BREAKING:
        args += ["--against", "../baseline"]
    config = case / "config.yaml"
    args += ["--config", str(config)] if config.exists() else ["--no-config"]
    return [*args, "-I", "."]


def uses_enum_intsize(case: Path) -> bool:
    """Return whether the options files of `case` use `enum_intsize`, new in nanopb 0.4.9."""
    return any("enum_intsize" in p.read_text(encoding="utf-8") for p in case.rglob("*.options"))


@pytest.mark.parametrize("case", CASES, ids=[f"{c.parent.name}/{c.name}" for c in CASES])
def test_fixture(case: Path, workdir: Path) -> None:
    if uses_enum_intsize(case) and not Nanopb(os.environ.get("NANOPB_DIR") or None).has_option(
        "enum_intsize"
    ):
        pytest.skip("this nanopb lacks enum_intsize")
    rc, out = run(case_args(case), case / "candidate", workdir / "out.txt")
    expected = case / "expected.txt"
    if UPDATE:
        expected.write_text(out, encoding="utf-8")
    assert out == expected.read_text(encoding="utf-8")
    rule = case.parent.name
    if case.name == "pass":
        assert rule not in out, "a passing case must not report its rule"
    else:
        assert out.startswith(rule) or f"{rule}" in out, "a failing case must report its rule"
        assert rc == (1 if any(line.startswith(f"{rule}:") for line in out.splitlines()) else 0)


def test_every_rule_has_fixtures() -> None:
    for rule in RULES.values():
        if rule.id.startswith("TEST_"):
            continue
        assert (FIXTURES / rule.id / "fail").is_dir(), f"{rule.id} has no failing case"
        assert (FIXTURES / rule.id / "pass").is_dir(), f"{rule.id} has no passing case"
