# SPDX-License-Identifier: Zlib
"""Share helpers of the rule checker tests."""

from __future__ import annotations

import contextlib
import os
import shutil
from collections.abc import Iterator
from pathlib import Path

import pytest

from nanopb_mcpp.checker import cli

HERE = Path(__file__).resolve().parent
REPO = HERE.parent.parent
FIXTURES = HERE / "fixtures"
#: Set to 1 to rewrite the expected outputs of the fixtures.
UPDATE = os.environ.get("UPDATE_CHECKER_EXPECTED") == "1"


@contextlib.contextmanager
def chdir(path: Path) -> Iterator[None]:
    old = os.getcwd()
    os.chdir(path)
    try:
        yield
    finally:
        os.chdir(old)


@pytest.fixture
def workdir(request: pytest.FixtureRequest) -> Iterator[Path]:
    """Return an empty directory below build/, removed after the test."""
    name = request.node.name.replace("[", "_").replace("]", "").replace("/", "_")
    path = REPO / "build" / "tests" / "checker" / name
    shutil.rmtree(path, ignore_errors=True)
    path.mkdir(parents=True)
    yield path
    shutil.rmtree(path, ignore_errors=True)


def run(args: list[str], cwd: Path, out: Path) -> tuple[int, str]:
    """Run the checker in-process in `cwd`; return its status and output."""
    with chdir(cwd):
        rc = cli.main([*args, "--output", str(out)])
    return rc, out.read_text(encoding="utf-8") if out.exists() else ""
