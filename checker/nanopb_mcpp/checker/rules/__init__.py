# SPDX-License-Identifier: Zlib
"""Hold the built-in rules and load the rules of plugins."""

from __future__ import annotations

import importlib
import sys
from collections.abc import Iterable
from importlib import metadata
from typing import Any, ClassVar

from ..findings import Category, Finding, Mode, Severity
from .base import Context, Rule
from .breaking import BREAKING_RULES
from .lint import LINT_RULES

ENTRY_POINT_GROUP = "nanopb_mcpp.checker.rules"


class SuppressionReason(Rule):
    """Report suppression comments that lack a reason or name an unknown rule.

    The engine reports these findings itself; the class gives the rule its
    ID, severity and documentation.
    """

    id = "SUPPRESSION_REASON"
    category = Category.SOURCE
    default = Severity.ERROR
    mode: ClassVar[Mode] = Mode.LINT
    summary = "Every suppression comment names a known rule and gives a reason."
    rationale = (
        "A suppression (`// nanopb-mcpp-check: ignore RULE_ID reason`) hides a "
        "finding from every later reader; the reason tells them why it is safe. A "
        "suppression without a reason does not suppress anything. The rule applies "
        "in both modes, to the files of the checked revision."
    )
    fix = "Name known rule IDs and give the reason after them."

    def check(self, ctx: Context) -> Iterable[Finding]:
        return ()


#: The rules that ship with nanopb-mcpp, in catalogue order.
BUILTIN_RULES: list[type[Rule]] = [*LINT_RULES, SuppressionReason, *BREAKING_RULES]


def _as_rules(obj: Any, origin: str) -> list[Rule]:
    if isinstance(obj, Rule):
        return [obj]
    if isinstance(obj, type) and issubclass(obj, Rule):
        return [obj()]
    if isinstance(obj, Iterable) and not isinstance(obj, (str, bytes)):
        out: list[Rule] = []
        for item in obj:
            out += _as_rules(item, origin)
        return out
    raise TypeError(f"{origin}: expected a Rule subclass, an instance or a list of them")


def load_object(spec: str) -> Any:
    """Return the object a ``module:attribute`` specification names."""
    module, _, attr = spec.partition(":")
    obj: Any = importlib.import_module(module)
    for part in attr.split(".") if attr else []:
        obj = getattr(obj, part)
    return obj


def all_rules(plugins: Iterable[str] = (), search_path: str | None = None) -> list[Rule]:
    """Return the built-in rules, the rules of entry points and those of `plugins`.

    `plugins` are ``module:attribute`` specifications; `search_path` is added to
    ``sys.path`` to import them (the directory of the configuration file).
    """
    rules: dict[str, Rule] = {r.id: r() for r in BUILTIN_RULES}
    sources: list[tuple[str, Any]] = []
    for ep in metadata.entry_points(group=ENTRY_POINT_GROUP):
        if ep.value == f"{__name__}:BUILTIN_RULES":
            continue
        sources.append((f"entry point {ep.name}", ep.load()))
    if plugins:
        added = search_path is not None and search_path not in sys.path
        if added:
            sys.path.insert(0, search_path or "")
        try:
            for spec in plugins:
                sources.append((f"plugin {spec}", load_object(spec)))
        finally:
            if added:
                sys.path.remove(search_path or "")
    for origin, obj in sources:
        for rule in _as_rules(obj, origin):
            if not rule.id:
                raise TypeError(f"{origin}: rule {type(rule).__name__} has no id")
            if rule.id in rules and type(rules[rule.id]) is not type(rule):
                raise TypeError(f"{origin}: rule ID {rule.id} is already taken")
            rules[rule.id] = rule
    return list(rules.values())


__all__ = ["BUILTIN_RULES", "ENTRY_POINT_GROUP", "Context", "Rule", "all_rules", "load_object"]
