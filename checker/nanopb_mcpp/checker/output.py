# SPDX-License-Identifier: Zlib
"""Write findings as text, JSON, SARIF 2.1.0 or GitHub workflow annotations."""

from __future__ import annotations

import json
from collections import Counter
from typing import Any

from nanopb_mcpp import __version__

from .findings import Finding, Severity
from .rules import Rule

FORMATS = ("text", "json", "sarif", "github")
DOCS_URL = "https://intergatedcircuits.github.io/nanopb-mcpp/checker/rules/"
INFO_URL = "https://github.com/IntergatedCircuits/nanopb-mcpp"
SARIF_SCHEMA = (
    "https://docs.oasis-open.org/sarif/sarif/v2.1.0/errata01/os/schemas/sarif-schema-2.1.0.json"
)


def text(findings: list[Finding]) -> str:
    """Return one line per finding, ``RULE: file:line: reason fix``, and a summary."""
    lines = []
    for f in findings:
        rule = f.rule if f.severity is Severity.ERROR else f"{f.rule} ({f.severity.value})"
        lines.append(f"{rule}: {f.location}: {f.message}")
    counts = Counter(f.severity for f in findings)
    if findings:
        parts = [
            f"{counts[s]} {s.value}{'s' if counts[s] != 1 else ''}"
            for s in (Severity.ERROR, Severity.WARNING, Severity.NOTE)
            if counts[s]
        ]
        lines.append(f"{len(findings)} findings: {', '.join(parts)}")
    else:
        lines.append("no findings")
    return "\n".join(lines) + "\n"


def to_json(findings: list[Finding]) -> str:
    doc = {
        "version": 1,
        "tool": {"name": "nanopb-mcpp-check", "version": __version__},
        "findings": [
            {
                "rule": f.rule,
                "severity": f.severity.value,
                "category": f.category.value,
                "file": f.file,
                "line": f.line,
                "column": f.column,
                "element": f.element,
                "reason": f.reason,
                "fix": f.fix,
                "message": f.message,
                **({"details": f.extra} if f.extra else {}),
            }
            for f in findings
        ],
    }
    return json.dumps(doc, indent=2) + "\n"


_LEVEL = {Severity.ERROR: "error", Severity.WARNING: "warning", Severity.NOTE: "note"}


def sarif(findings: list[Finding], rules: list[Rule]) -> str:
    """Return a SARIF 2.1.0 log for GitHub code scanning."""
    used = sorted({f.rule for f in findings})
    by_id = {r.id: r for r in rules}
    descriptors: list[dict[str, Any]] = []
    index: dict[str, int] = {}
    for rid in [r.id for r in rules] + [u for u in used if u not in by_id]:
        if rid in index:
            continue
        index[rid] = len(descriptors)
        r = by_id.get(rid)
        d: dict[str, Any] = {"id": rid, "name": rid.title().replace("_", "")}
        if r is not None:
            d["shortDescription"] = {"text": r.summary or rid}
            if r.rationale:
                d["fullDescription"] = {"text": r.rationale}
            d["help"] = {"text": f"{r.rationale}\n\nFix: {r.fix}".strip()}
            d["helpUri"] = DOCS_URL + rid.lower().replace("_", "-") + ".html"
            level = _LEVEL.get(r.default, "none")
            d["defaultConfiguration"] = {"level": level}
            d["properties"] = {"category": r.category.value, "tags": [r.category.value]}
        descriptors.append(d)
    results = []
    for f in findings:
        loc: dict[str, Any] = {
            "physicalLocation": {
                "artifactLocation": {"uri": f.file or ".", "uriBaseId": "%SRCROOT%"},
            },
        }
        if f.line:
            region: dict[str, Any] = {"startLine": f.line}
            if f.column:
                region["startColumn"] = f.column
            loc["physicalLocation"]["region"] = region
        if f.element:
            loc["logicalLocations"] = [{"fullyQualifiedName": f.element}]
        result: dict[str, Any] = {
            "ruleId": f.rule,
            "ruleIndex": index[f.rule],
            "level": _LEVEL.get(f.severity, "none"),
            "message": {"text": f.message},
            "locations": [loc],
            "partialFingerprints": {
                "nanopbMcppCheck/v1": f"{f.rule}:{f.element}:{f.reason}",
            },
        }
        if f.extra:
            result["properties"] = dict(f.extra)
        results.append(result)
    log = {
        "$schema": SARIF_SCHEMA,
        "version": "2.1.0",
        "runs": [
            {
                "tool": {
                    "driver": {
                        "name": "nanopb-mcpp-check",
                        "version": __version__,
                        "semanticVersion": __version__,
                        "informationUri": INFO_URL,
                        "rules": descriptors,
                    }
                },
                "originalUriBaseIds": {"%SRCROOT%": {"description": {"text": "repository root"}}},
                "results": results,
            }
        ],
    }
    return json.dumps(log, indent=2) + "\n"


def _escape_data(s: str) -> str:
    return s.replace("%", "%25").replace("\r", "%0D").replace("\n", "%0A")


def _escape_property(s: str) -> str:
    return _escape_data(s).replace(":", "%3A").replace(",", "%2C")


def github(findings: list[Finding]) -> str:
    """Return GitHub workflow commands that annotate the findings."""
    lines = []
    for f in findings:
        cmd = {Severity.ERROR: "error", Severity.WARNING: "warning"}.get(f.severity, "notice")
        props = [f"file={_escape_property(f.file)}"]
        if f.line:
            props.append(f"line={f.line}")
        if f.column:
            props.append(f"col={f.column}")
        props.append(f"title={_escape_property(f.rule)}")
        lines.append(f"::{cmd} {','.join(props)}::{_escape_data(f.message)}")
    return "\n".join(lines) + ("\n" if lines else "")


def render(fmt: str, findings: list[Finding], rules: list[Rule]) -> str:
    if fmt == "text":
        return text(findings)
    if fmt == "json":
        return to_json(findings)
    if fmt == "sarif":
        return sarif(findings, rules)
    if fmt == "github":
        return github(findings)
    raise ValueError(f"unknown format {fmt}")
