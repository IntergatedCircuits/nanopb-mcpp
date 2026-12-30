# SPDX-License-Identifier: Zlib
"""Check that every rule has an up-to-date documentation page."""

from __future__ import annotations

from nanopb_mcpp.checker.docs import page_name, render
from nanopb_mcpp.checker.rules import BUILTIN_RULES

from .conftest import FIXTURES, REPO

PAGES = REPO / "docs" / "checker" / "rules"


def test_rule_pages_are_up_to_date() -> None:
    for name, text in render(FIXTURES).items():
        path = PAGES / name
        assert path.exists(), f"{path} is missing; run python -m nanopb_mcpp.checker.docs"
        assert path.read_text() == text, (
            f"{path} is out of date; run "
            "python -m nanopb_mcpp.checker.docs docs/checker/rules tests/checker/fixtures"
        )


def test_every_page_has_reason_examples_and_fix() -> None:
    for cls in BUILTIN_RULES:
        text = (PAGES / f"{page_name(cls.id)}.rst").read_text()
        for heading in ("Reason", "Failing example", "Passing example", "Fix"):
            assert f"\n{heading}\n" in text, f"{cls.id}: no {heading}"
        assert cls.rationale, cls.id
        assert cls.fix, cls.id
        assert cls.summary, cls.id
