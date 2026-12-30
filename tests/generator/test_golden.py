# SPDX-License-Identifier: Zlib
"""Compare the generated code of the fixture corpus with the checked-in output.

On a mismatch the test shows the diff. After an intended change, run
``python tests/generator/update_golden.py`` and commit the new expected
files, so that the change is visible in review. The same expected
files must result with every supported nanopb and protobuf version.
"""

from __future__ import annotations

import difflib

import pytest
from support import CASES, EXPECTED, Case

PARAMS = [(c, e) for c in CASES for e in c.enum_sizes]


@pytest.mark.parametrize(("case", "enum_size"), PARAMS, ids=[f"{c.name}-{e}" for c, e in PARAMS])
def test_golden(case: Case, enum_size: str) -> None:
    if not case.supported():
        pytest.skip(f"this nanopb lacks the options {', '.join(case.needs_options)}")
    got = case.run(enum_size)
    base = EXPECTED / case.name / enum_size
    expected = {
        p.relative_to(base).as_posix(): p.read_text(encoding="utf-8")
        for p in sorted(base.rglob("*"))
        if p.is_file()
    }
    assert sorted(got) == sorted(expected), "generated files differ from tests/golden/expected"
    problems = []
    for name, content in got.items():
        if content != expected[name]:
            diff = difflib.unified_diff(
                expected[name].splitlines(keepends=True),
                content.splitlines(keepends=True),
                f"expected/{case.name}/{enum_size}/{name}",
                f"generated/{name}",
            )
            problems.append("".join(diff))
    assert not problems, (
        "generated code differs from the golden files; if intended, run "
        "python tests/generator/update_golden.py\n" + "\n".join(problems)
    )
