# SPDX-License-Identifier: Zlib
"""Run the rules of a mode, apply severities and suppressions."""

from __future__ import annotations

import dataclasses
import fnmatch

from .config import Config
from .findings import Finding, Severity
from .rules import Context, Rule
from .suppress import Suppression, scan

SUPPRESSION_RULE = "SUPPRESSION_REASON"


def severity(rule: Rule, config: Config) -> Severity:
    """Return the severity of `rule` under `config`."""
    override = config.severity_override(rule.id, rule.category)
    if override is not None:
        return override
    default = rule.default_severity(config)
    cat = config.category_severity(rule.category)
    if cat is not None and (default is not Severity.OFF or cat is Severity.OFF):
        return cat
    return default


def _read(path: str) -> str | None:
    try:
        with open(path, encoding="utf-8") as fh:
            return fh.read()
    except (OSError, UnicodeDecodeError):
        return None


def run(ctx: Context, rules: list[Rule]) -> list[Finding]:
    """Return the findings of the rules of `ctx.mode`, sorted, with suppressions applied."""
    by_id = {r.id: r for r in rules}
    findings: list[Finding] = []
    for rule in rules:
        if rule.mode is not ctx.mode or rule.id == SUPPRESSION_RULE:
            continue
        sev = severity(rule, ctx.config)
        if sev is Severity.OFF:
            continue
        for f in rule.check(ctx):
            findings.append(dataclasses.replace(f, severity=sev, category=rule.category))

    files = {ctx.candidate.display(n) for n in ctx.candidate.inputs}
    files |= {f.file for f in findings if f.file}
    suppressions: list[Suppression] = []
    for path in sorted(files):
        text = _read(path)
        if text is not None:
            suppressions += scan(path, text)

    meta = by_id.get(SUPPRESSION_RULE)
    meta_sev = severity(meta, ctx.config) if meta else Severity.ERROR
    valid: list[Suppression] = []
    for s in suppressions:
        unknown = [r for r in s.rules if not any(fnmatch.fnmatchcase(i, r) for i in by_id)]
        problem = ""
        if not s.reason:
            problem = "gives no reason, so it does not suppress anything"
        elif unknown:
            problem = f"names unknown rule {', '.join(unknown)}"
        if problem:
            if meta_sev is not Severity.OFF and meta is not None:
                findings.append(
                    Finding(
                        rule=SUPPRESSION_RULE,
                        file=s.file,
                        line=s.line,
                        element=",".join(s.rules),
                        reason=f"the suppression of {', '.join(s.rules)} {problem}",
                        fix=meta.fix,
                        severity=meta_sev,
                        category=meta.category,
                    )
                )
            if not s.reason:
                continue
        valid.append(s)

    def suppressed(f: Finding) -> bool:
        if f.rule == SUPPRESSION_RULE:
            return False
        return any(
            s.file == f.file
            and f.line in (s.target, s.line)
            and any(fnmatch.fnmatchcase(f.rule, r) for r in s.rules)
            for s in valid
        )

    kept = [f for f in findings if not suppressed(f)]
    unique: dict[tuple[str, str, int, str], Finding] = {}
    for f in kept:
        unique.setdefault((f.rule, f.file, f.line, f.reason), f)
    return sorted(unique.values(), key=Finding.sort_key)


def exit_status(findings: list[Finding]) -> int:
    """Return 1 when an error-level finding remains, 0 otherwise."""
    return 1 if any(f.severity is Severity.ERROR for f in findings) else 0
