# SPDX-License-Identifier: Zlib
"""Run ``nanopb-mcpp-check``.

Exit status: 0 without error-level findings, 1 with them, 2 when the inputs
or the configuration cannot be read.
"""

from __future__ import annotations

import argparse
import os
import sys

from nanopb_mcpp import __version__

from . import config as configmod
from . import engine, output
from .findings import Mode, Severity
from .rules import Context, all_rules
from .snapshot import InputError, Inputs, load, load_baseline


def _parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="nanopb-mcpp-check",
        description="Check proto3 schemas for problems of nanopb and nanopb-mcpp peers.",
    )
    p.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    sub = p.add_subparsers(dest="command", required=True)

    def common(sp: argparse.ArgumentParser) -> None:
        sp.add_argument("files", nargs="*", help="proto files to check (default: all below -I)")
        sp.add_argument(
            "-I",
            "--proto-path",
            action="append",
            default=[],
            metavar="DIR",
            help="import path for proto files; also searched for .options files",
        )
        sp.add_argument(
            "--descriptor-set",
            metavar="FILE",
            help="FileDescriptorSet with source info instead of proto files",
        )
        sp.add_argument(
            "-f",
            "--options-file",
            action="append",
            default=[],
            metavar="FILE",
            help="nanopb options file for all proto files (as nanopb's -f)",
        )
        sp.add_argument(
            "--options-path",
            action="append",
            default=[],
            metavar="DIR",
            help="further directory searched for <name>.options files",
        )
        sp.add_argument(
            "--nanopb-opt",
            action="append",
            default=[],
            metavar="OPT",
            help="further nanopb command-line option, such as -smax_size:16",
        )
        sp.add_argument(
            "--nanopb-dir",
            metavar="DIR",
            help="nanopb checkout whose generator to use (default: nanopb package)",
        )
        sp.add_argument(
            "--config",
            metavar="FILE",
            help=".nanopb-mcpp-check.yaml or pyproject.toml (default: search)",
        )
        sp.add_argument("--no-config", action="store_true", help="ignore configuration files")
        sp.add_argument(
            "--format", choices=output.FORMATS, default="text", help="output format (default: text)"
        )
        sp.add_argument("--output", "-o", metavar="FILE", help="write the output to FILE")
        sp.add_argument("--sarif", metavar="FILE", help="also write a SARIF log to FILE")
        sp.add_argument("--json", metavar="FILE", help="also write JSON to FILE")
        sp.add_argument(
            "--enable",
            action="append",
            default=[],
            metavar="RULE[=SEVERITY]",
            help="enable a rule or a wildcard of rules, with a severity",
        )
        sp.add_argument(
            "--disable",
            action="append",
            default=[],
            metavar="RULE",
            help="disable a rule or a wildcard of rules",
        )

    lint = sub.add_parser("lint", help="check one revision of a schema")
    common(lint)
    breaking = sub.add_parser("breaking", help="compare a revision with a baseline")
    common(breaking)
    breaking.add_argument(
        "--against",
        required=True,
        metavar="BASELINE",
        help="git reference, directory or descriptor set of the baseline",
    )
    rules = sub.add_parser("rules", help="list the rules")
    rules.add_argument("--config", metavar="FILE")
    rules.add_argument("--no-config", action="store_true")
    return p


def _config(args: argparse.Namespace) -> configmod.Config:
    if args.no_config:
        return configmod.Config()
    path = args.config or configmod.discover()
    return configmod.read(path) if path else configmod.Config()


def _apply_overrides(cfg: configmod.Config, args: argparse.Namespace) -> None:
    for spec in args.enable:
        rule, _, sev = spec.partition("=")
        cfg.rules[rule] = Severity.parse(sev) if sev else Severity.ERROR
    for rule in args.disable:
        cfg.rules[rule] = Severity.OFF


def _inputs(args: argparse.Namespace, cfg: configmod.Config) -> Inputs:
    return Inputs(
        proto_paths=args.proto_path or cfg.proto_paths,
        files=args.files or cfg.files,
        options_files=args.options_file or cfg.options_files,
        options_paths=args.options_path or cfg.options_paths,
        nanopb_args=list(args.nanopb_opt),
        descriptor_set=args.descriptor_set,
        nanopb_dir=args.nanopb_dir,
    )


def _write(path: str | None, text: str) -> None:
    if path is None or path == "-":
        sys.stdout.write(text)
        return
    with open(path, "w", encoding="utf-8") as fh:
        fh.write(text)


def main(argv: list[str] | None = None) -> int:
    args = _parser().parse_args(argv)
    try:
        cfg = _config(args)
        search = os.path.dirname(os.path.abspath(cfg.path)) if cfg.path else os.getcwd()
        rules = all_rules(cfg.plugins, search)
    except (configmod.ConfigError, ImportError, TypeError, AttributeError, ValueError) as e:
        sys.stderr.write(f"nanopb-mcpp-check: {e}\n")
        return 2
    if args.command == "rules":
        for r in rules:
            sev = engine.severity(r, cfg).value
            sys.stdout.write(
                f"{r.id:24} {r.mode.value:8} {r.category.value:7} {sev:8} {r.summary}\n"
            )
        return 0
    try:
        _apply_overrides(cfg, args)
    except ValueError as e:
        sys.stderr.write(f"nanopb-mcpp-check: {e}\n")
        return 2
    inputs = _inputs(args, cfg)
    try:
        candidate = load(inputs)
        mode = Mode.LINT if args.command == "lint" else Mode.BREAKING
        baseline = load_baseline(args.against, inputs) if mode is Mode.BREAKING else None
    except InputError as e:
        sys.stderr.write(f"nanopb-mcpp-check: {e}\n")
        return 2
    ctx = Context(mode=mode, config=cfg, candidate=candidate, baseline=baseline)
    findings = engine.run(ctx, rules)
    _write(args.output, output.render(args.format, findings, rules))
    if args.sarif:
        _write(args.sarif, output.sarif(findings, rules))
    if args.json:
        _write(args.json, output.to_json(findings))
    return engine.exit_status(findings)


def entry_point() -> None:
    sys.exit(main())


if __name__ == "__main__":
    entry_point()
