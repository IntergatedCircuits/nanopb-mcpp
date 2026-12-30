# SPDX-License-Identifier: Zlib
"""Define what a rule is and what it sees.

A rule is a class with an ID, a category, a default severity and a mode,
and a `check()` method that yields findings. Lint rules see one revision
(`Context.candidate`), breaking rules also the baseline
(`Context.baseline`). Both are `nanopb_mcpp.checker.snapshot.Snapshot`
objects: the nanopb model of the generator (`Snapshot.schema`) and the raw
descriptors with their source locations.

Projects add rules by publishing a `Rule` subclass, an instance or a list of
them in the entry-point group ``nanopb_mcpp.checker.rules``, or by naming
them in the ``plugins`` key of the configuration.
"""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass
from typing import Any, ClassVar

from nanopb_mcpp import model

from ..config import Config
from ..findings import Category, Finding, Mode, Severity
from ..snapshot import Snapshot


@dataclass
class Context:
    """Give a rule what it checks and how it is configured."""

    mode: Mode
    config: Config
    candidate: Snapshot
    baseline: Snapshot | None = None

    def options(self, rule: str) -> dict[str, Any]:
        """Return the free-form options the configuration gives `rule`."""
        return self.config.rule_options.get(rule, {})


class Rule:
    """Check one property of a schema.

    Subclasses set the class attributes and implement `check()`.
    `rationale` and `fix` feed the rule's documentation page.
    """

    id: ClassVar[str] = ""
    category: ClassVar[Category] = Category.SOURCE
    default: ClassVar[Severity] = Severity.ERROR
    mode: ClassVar[Mode] = Mode.LINT
    summary: ClassVar[str] = ""
    rationale: ClassVar[str] = ""
    fix: ClassVar[str] = ""

    def default_severity(self, config: Config) -> Severity:
        """Return the severity when the configuration sets none."""
        return self.default

    def check(self, ctx: Context) -> Iterable[Finding]:
        raise NotImplementedError

    def finding(
        self,
        ctx: Context,
        location: model.Location,
        element: str,
        reason: str,
        fix: str | None = None,
        **extra: str,
    ) -> Finding:
        """Return a finding of this rule at `location` of the candidate."""
        return Finding(
            rule=self.id,
            file=ctx.candidate.display(location.file),
            line=location.line,
            column=location.column,
            element=element,
            reason=reason,
            fix=self.fix if fix is None else fix,
            category=self.category,
            extra=dict(extra),
        )
