# SPDX-License-Identifier: Zlib
"""Test the checker's operation: inputs, baselines, configuration, suppressions, outputs."""

from __future__ import annotations

import hashlib
import json
import os
import shutil
import subprocess
import sys
import urllib.request
from pathlib import Path
from typing import Any

import jsonschema
import pytest

from nanopb_mcpp.checker import config as configmod
from nanopb_mcpp.checker import output, suppress
from nanopb_mcpp.checker.findings import Category, Severity
from nanopb_mcpp.checker.rules import Rule, all_rules
from nanopb_mcpp.checker.snapshot import proto_name

from .conftest import FIXTURES, REPO, chdir, run

NEG = FIXTURES / "ENUM_NO_NEGATIVE" / "fail" / "candidate"
BOUNDED = FIXTURES / "BOUNDED" / "fail" / "candidate"


def copy_case(src: Path, dest: Path) -> Path:
    shutil.copytree(src, dest, dirs_exist_ok=True)
    return dest


# --- inputs and baselines ---------------------------------------------------------


def test_repository_fixtures_and_examples_are_clean(workdir: Path) -> None:
    """The repository's own schemas pass the default rules without errors."""
    for proto_path in ("tests/golden/naming", "examples/cmake/proto"):
        rc, out = run(["lint", "--no-config", "-I", proto_path], REPO, workdir / "out.txt")
        assert rc == 0, out
        assert not any(line.startswith(("BOUNDED", "OPTIONS_")) for line in out.splitlines())


def test_descriptor_set_input(workdir: Path) -> None:
    from grpc_tools import protoc

    fds = workdir / "set.binpb"
    with chdir(NEG):
        assert (
            protoc.main(
                ["protoc", "-I.", "--include_source_info", f"--descriptor_set_out={fds}", "a.proto"]
            )
            == 0
        )
    rc, out = run(["lint", "--no-config", "--descriptor-set", str(fds)], NEG, workdir / "o.txt")
    assert rc == 1
    assert out.startswith("ENUM_NO_NEGATIVE: a.proto:8:")


def test_breaking_against_descriptor_set(workdir: Path) -> None:
    from grpc_tools import protoc

    case = FIXTURES / "FIELD_TYPE_KEPT" / "fail"
    fds = workdir / "base.binpb"
    with chdir(case / "baseline"):
        assert (
            protoc.main(
                ["protoc", "-I.", "--include_source_info", f"--descriptor_set_out={fds}", "a.proto"]
            )
            == 0
        )
    rc, out = run(
        ["breaking", "--no-config", "--against", str(fds), "-I", "."],
        case / "candidate",
        workdir / "o.txt",
    )
    assert rc == 1
    assert out == (case / "expected.txt").read_text()


def test_breaking_against_git_reference(workdir: Path) -> None:
    case = FIXTURES / "ENUM_SIZE_KEPT" / "fail"
    repo = workdir / "repo"
    (repo / "proto").mkdir(parents=True)

    def git(*args: str) -> None:
        subprocess.run(
            ["git", "-c", "user.name=t", "-c", "user.email=t@example.com", *args],
            cwd=repo,
            check=True,
            capture_output=True,
        )

    git("init", "-q", "-b", "main")
    shutil.copy(case / "baseline" / "device.proto", repo / "proto")
    git("add", ".")
    git("commit", "-q", "-m", "baseline")
    shutil.copy(case / "candidate" / "device.proto", repo / "proto")
    rc, out = run(
        ["breaking", "--no-config", "--against", "HEAD", "-I", "proto"], repo, workdir / "o.txt"
    )
    assert rc == 1
    assert "ENUM_SIZE_KEPT: proto/device.proto:14: enum Kind grows from 1 to 2 bytes" in out
    # from a subdirectory, the paths of the command line are relative to it
    rc, out = run(["breaking", "--no-config", "--against", "HEAD"], repo / "proto", workdir / "p")
    assert "ENUM_SIZE_KEPT: device.proto:14:" in out


def _git_repo_with_removed_field(repo: Path) -> None:
    """Commit a message with two fields, then remove one in the working tree."""
    (repo / "proto").mkdir(parents=True)

    def git(*args: str) -> None:
        subprocess.run(
            ["git", "-c", "user.name=t", "-c", "user.email=t@example.com", *args],
            cwd=repo,
            check=True,
            capture_output=True,
        )

    head = 'syntax = "proto3";\nmessage A {\n  int32 x = 1;\n'
    git("init", "-q", "-b", "main")
    (repo / "proto" / "a.proto").write_text(head + "  int32 y = 2;\n}\n")
    git("add", ".")
    git("commit", "-q", "-m", "baseline")
    (repo / "proto" / "a.proto").write_text(head + "}\n")


def test_breaking_against_git_reference_with_absolute_paths(workdir: Path) -> None:
    """Absolute paths in the working copy name the baseline's files, not the candidate's."""
    repo = workdir / "repo"
    _git_repo_with_removed_field(repo)
    proto = str(repo / "proto")
    removed = "FIELD_NUMBER_KEPT: proto/a.proto:2: field A.y = 2 was removed"
    for files in ([f"{proto}/a.proto"], ["proto/a.proto"], []):
        rc, out = run(
            ["breaking", "--no-config", "--against", "main", "-I", proto, *files],
            repo,
            workdir / "o.txt",
        )
        assert rc == 1, (files, out)
        assert out.startswith(removed), (files, out)
    # from a subdirectory, absolute paths are placed relative to the repository top
    rc, out = run(
        ["breaking", "--no-config", "--against", "main", "-I", proto, f"{proto}/a.proto"],
        repo / "proto",
        workdir / "o.txt",
    )
    assert rc == 1
    assert out.startswith("FIELD_NUMBER_KEPT: a.proto:2:")


@pytest.mark.skipif(sys.platform == "win32", reason="creating links needs privileges")
def test_proto_path_through_a_symbolic_link(workdir: Path) -> None:
    """A proto path that is a link holds the files of its target, as below macOS's /var."""
    (workdir / "real").mkdir()
    (workdir / "link").symlink_to("real")
    file = workdir / "real" / "a.proto"
    assert proto_name(str(file), [str(workdir / "link")]) == "a.proto"
    assert proto_name(str(workdir / "link" / "a.proto"), [str(workdir / "real")]) == "a.proto"


def test_breaking_against_directory_with_absolute_paths(workdir: Path) -> None:
    repo = workdir / "repo"
    _git_repo_with_removed_field(repo)
    base = workdir / "base" / "proto"
    base.mkdir(parents=True)
    base.joinpath("a.proto").write_text(
        'syntax = "proto3";\nmessage A {\n  int32 x = 1;\n  int32 y = 2;\n}\n'
    )
    proto = str(repo / "proto")
    rc, out = run(
        ["breaking", "--no-config", "--against", "../base", "-I", proto, f"{proto}/a.proto"],
        repo,
        workdir / "o.txt",
    )
    assert rc == 1, out
    assert out.startswith("FIELD_NUMBER_KEPT: proto/a.proto:2:")


def test_breaking_rejects_absolute_file_outside_compared_tree(
    workdir: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    repo = workdir / "repo"
    _git_repo_with_removed_field(repo)
    ext = workdir / "ext"
    ext.mkdir()
    shutil.copy(repo / "proto" / "a.proto", ext / "e.proto")
    rc, _ = run(
        ["breaking", "--no-config", "--against", "main", "-I", str(ext), str(ext / "e.proto")],
        repo,
        workdir / "o.txt",
    )
    assert rc == 2
    assert "is outside the compared tree" in capsys.readouterr().err


def test_bad_inputs_give_status_2(workdir: Path, capsys: pytest.CaptureFixture[str]) -> None:
    rc, _ = run(["lint", "--no-config", "-I", "missing"], workdir, workdir / "o.txt")
    assert rc == 2
    rc, _ = run(["breaking", "--no-config", "--against", "no-such-ref-xyz"], NEG, workdir / "o.txt")
    assert rc == 2
    assert "not a directory, a file or a git reference" in capsys.readouterr().err


# --- configuration --------------------------------------------------------------


def test_config_from_yaml_and_pyproject(workdir: Path) -> None:
    case = copy_case(NEG, workdir / "c")
    (case / ".nanopb-mcpp-check.yaml").write_text("rules:\n  ENUM_NO_NEGATIVE: warning\n")
    rc, out = run(["lint", "-I", "."], case, workdir / "o.txt")
    assert rc == 0
    assert out.startswith("ENUM_NO_NEGATIVE (warning):")
    (case / ".nanopb-mcpp-check.yaml").unlink()
    (case / "pyproject.toml").write_text(
        '[tool.nanopb-mcpp-check]\ncategories = { wire = "off" }\n'
    )
    rc, out = run(["lint", "-I", "."], case, workdir / "o.txt")
    assert (rc, out) == (0, "no findings\n")


def test_config_inputs_and_relative_paths(workdir: Path) -> None:
    case = copy_case(BOUNDED.parent, workdir / "c")
    (case / "check.yaml").write_text("inputs:\n  proto_paths: [candidate]\n")
    rc, out = run(["lint", "--config", "check.yaml"], case, workdir / "o.txt")
    assert rc == 1
    assert out.startswith("BOUNDED: candidate/a.proto:7:")


def test_severity_resolution() -> None:
    cfg = configmod.from_dict(
        {
            "rules": {"STYLE_*": "warning", "STYLE_FILE_LAYOUT": "off", "ENUM_NO_NEGATIVE": False},
            "categories": {"nanopb": "note"},
        }
    )
    sev = {r.id: r for r in all_rules()}
    from nanopb_mcpp.checker.engine import severity

    assert severity(sev["STYLE_ENUM_ZERO_VALUE"], cfg) is Severity.WARNING
    assert severity(sev["STYLE_FILE_LAYOUT"], cfg) is Severity.OFF
    assert severity(sev["ENUM_NO_NEGATIVE"], cfg) is Severity.OFF
    assert severity(sev["BOUNDED"], cfg) is Severity.NOTE
    assert severity(sev["MAX_SIZE"], cfg) is Severity.OFF  # off rules stay off
    cfg.max_encoded_size = 64
    assert severity(sev["MAX_SIZE"], configmod.from_dict({"limits": {"max_encoded_size": 64}})) is (
        Severity.ERROR
    )


@pytest.mark.parametrize(
    ("data", "message"),
    [
        ({"rule": {}}, "unknown configuration keys rule"),
        ({"rules": {"X": "fatal"}}, "unknown severity 'fatal'"),
        ({"categories": {"style": "off"}}, "unknown category 'style'"),
        ({"target": {"enum_size": "short"}}, "target.enum_size must be int or nanopb"),
        ({"target": {"peers": ["java"]}}, "unknown peer 'java'"),
        ({"roots": [1]}, "roots must be a list of strings"),
    ],
)
def test_config_errors(data: dict[str, object], message: str) -> None:
    with pytest.raises(configmod.ConfigError, match=message):
        configmod.from_dict(data)


def test_command_line_overrides(workdir: Path) -> None:
    rc, out = run(
        ["lint", "--no-config", "--disable", "ENUM_NO_NEGATIVE", "-I", "."], NEG, workdir / "o"
    )
    assert (rc, out) == (0, "no findings\n")
    rc, out = run(
        ["lint", "--no-config", "--enable", "STYLE_*=note", "-I", "."], NEG, workdir / "o"
    )
    assert "STYLE_ENUM_VALUE_PREFIX" not in out  # LEVEL_LOW has the prefix
    assert "ENUM_NO_NEGATIVE:" in out


# --- suppressions -----------------------------------------------------------------


def test_suppression_scan() -> None:
    text = (
        "message A {\n"
        "  // nanopb-mcpp-check: ignore BOUNDED, CPP_NAME_CONFLICT checked by hand\n"
        "  // another comment\n"
        "\n"
        "  string class = 1;\n"
        "  string b = 2;  // nanopb-mcpp-check: ignore BOUNDED legacy */\n"
        "}\n"
    )
    a, b = suppress.scan("a.proto", text)
    assert (a.line, a.target, a.rules, a.reason) == (
        2,
        5,
        ("BOUNDED", "CPP_NAME_CONFLICT"),
        "checked by hand",
    )
    assert (b.line, b.target, b.rules, b.reason) == (6, 6, ("BOUNDED",), "legacy")


def test_suppression_in_options_file_and_unknown_rule(workdir: Path) -> None:
    case = copy_case(FIXTURES / "OPTIONS_UNUSED" / "fail" / "candidate", workdir / "c")
    opts = case / "a.options"
    opts.write_text(
        opts.read_text().replace(
            "fx.A.nmae", "# nanopb-mcpp-check: ignore OPTIONS_UNUSED kept for old peers\nfx.A.nmae"
        )
        + "# nanopb-mcpp-check: ignore NO_SUCH_RULE because\n"
    )
    rc, out = run(["lint", "--no-config", "-I", "."], case, workdir / "o.txt")
    assert "OPTIONS_UNUSED" not in out
    assert (
        "SUPPRESSION_REASON: a.options:5: the suppression of NO_SUCH_RULE names unknown rule" in out
    )
    assert rc == 1


def test_suppression_without_reason_in_breaking_mode(workdir: Path) -> None:
    """In breaking mode too, a suppression without a reason is a finding."""
    case = copy_case(FIXTURES / "NAME_KEPT" / "fail", workdir / "c")
    proto = case / "candidate" / "a.proto"
    proto.write_text(
        proto.read_text().replace(
            "  int32 velocity = 1;",
            "  // nanopb-mcpp-check: ignore NAME_KEPT\n  int32 velocity = 1;",
        )
    )
    rc, out = run(
        ["breaking", "--no-config", "--against", "../baseline", "-I", "."],
        case / "candidate",
        workdir / "o.txt",
    )
    assert "SUPPRESSION_REASON: a.proto:7: the suppression of NAME_KEPT gives no reason" in out
    assert "field fx.A.speed is renamed to velocity" in out
    assert rc == 1


def test_int_size_kept_names_a_type_change(workdir: Path) -> None:
    """INT_SIZE_KEPT blames the type, not int_size, when the proto type narrows."""
    for side, ftype in (("baseline", "int64"), ("candidate", "int32")):
        (workdir / side).mkdir()
        (workdir / side / "a.proto").write_text(
            f'syntax = "proto3";\npackage fx;\nmessage A {{\n  {ftype} v = 1;\n}}\n'
        )
    rc, out = run(
        ["breaking", "--no-config", "--against", "../baseline", "-I", "."],
        workdir / "candidate",
        workdir / "o.txt",
    )
    assert (
        "INT_SIZE_KEPT: a.proto:4: field fx.A.v narrows from 64 to 32 bits (type int64 to int32)"
        in out
    )
    assert "Keep the type int64, or add a new field with a new number." in out
    assert rc == 1


# --- outputs ----------------------------------------------------------------------


def test_json_output(workdir: Path) -> None:
    rc, out = run(["lint", "--no-config", "--format", "json", "-I", "."], NEG, workdir / "o")
    doc = json.loads(out)
    assert rc == 1
    (f,) = doc["findings"]
    assert f == {
        "rule": "ENUM_NO_NEGATIVE",
        "severity": "error",
        "category": "wire",
        "file": "a.proto",
        "line": 8,
        "column": 3,
        "element": "fx.Level.LEVEL_LOW",
        "reason": f["reason"],
        "fix": "Use a value of zero or more.",
        "message": f["message"],
    }


#: SHA-256 of the OASIS SARIF 2.1.0 schema (errata 01) at `output.SARIF_SCHEMA`.
SARIF_SCHEMA_SHA256 = "c3b4bb2d6093897483348925aaa73af03b3e3f4bd4ca38cef26dcb4212a2682e"


def sarif_schema() -> Any:
    """Return the SARIF 2.1.0 schema, downloaded on first use and kept below build/.

    Skip the calling test when the download fails, unless it runs in CI.
    """
    cache = REPO / "build" / "tests" / "sarif-schema-2.1.0.json"
    if not cache.is_file():
        try:
            with urllib.request.urlopen(output.SARIF_SCHEMA, timeout=30) as resp:
                data = resp.read()
        except OSError as exc:
            if os.environ.get("CI"):
                raise
            pytest.skip(f"cannot download the SARIF schema: {exc}")
        cache.parent.mkdir(parents=True, exist_ok=True)
        part = cache.with_name(f"{cache.name}.{os.getpid()}")
        part.write_bytes(data)
        part.replace(cache)
    data = cache.read_bytes()
    digest = hashlib.sha256(data).hexdigest()
    assert digest == SARIF_SCHEMA_SHA256, f"{output.SARIF_SCHEMA} changed: SHA-256 {digest}"
    return json.loads(data)


def test_sarif_validates_against_schema(workdir: Path) -> None:
    """The SARIF log is valid SARIF 2.1.0."""
    schema = sarif_schema()
    for case in (NEG, FIXTURES / "NAME_KEPT" / "fail" / "candidate"):
        args = ["lint", "--no-config", "-I", "."]
        if (case.parent / "baseline").is_dir():
            args = ["breaking", "--no-config", "--against", "../baseline", "-I", "."]
        _, out = run([*args, "--format", "sarif"], case, workdir / "o.sarif")
        log = json.loads(out)
        jsonschema.Draft4Validator(schema).validate(log)
        results = log["runs"][0]["results"]
        assert results
        rules = log["runs"][0]["tool"]["driver"]["rules"]
        for r in results:
            assert rules[r["ruleIndex"]]["id"] == r["ruleId"]
            assert r["locations"][0]["physicalLocation"]["region"]["startLine"] >= 1


def test_extra_outputs(workdir: Path) -> None:
    sarif, js = workdir / "x.sarif", workdir / "x.json"
    rc, _ = run(
        ["lint", "--no-config", "-I", ".", "--sarif", str(sarif), "--json", str(js)],
        NEG,
        workdir / "o",
    )
    assert rc == 1
    assert json.loads(sarif.read_text())["version"] == "2.1.0"
    assert json.loads(js.read_text())["findings"][0]["rule"] == "ENUM_NO_NEGATIVE"


def test_github_annotations(workdir: Path) -> None:
    case = FIXTURES / "CPP_NAME_CONFLICT" / "fail" / "candidate"
    rc, out = run(["lint", "--no-config", "--format", "github", "-I", "."], case, workdir / "o")
    assert rc == 0  # warnings only
    first = out.splitlines()[0]
    assert first.startswith("::warning file=a.proto,line=7,col=3,title=CPP_NAME_CONFLICT::")
    from nanopb_mcpp.checker.findings import Finding
    from nanopb_mcpp.checker.output import github

    text = github([Finding("R", "a,b:c.proto", 1, "e", "50% done\nnext", "")])
    assert text == "::error file=a%2Cb%3Ac.proto,line=1,title=R::50%25 done%0Anext.\n"


# --- plugins ----------------------------------------------------------------------


PLUGIN = """
from nanopb_mcpp.checker import Category, Finding, Mode, Rule, Severity


class NoTimestamps(Rule):
    id = "TEST_NO_UINT64"
    category = Category.SOURCE
    default = Severity.WARNING
    mode = Mode.LINT
    summary = "No uint64 fields."

    def check(self, ctx):
        limit = ctx.options(self.id).get("type", "uint64")
        for msg in ctx.candidate.input_messages():
            for f in msg.all_fields():
                if f.proto_type == limit:
                    yield self.finding(ctx, f.location, f.name, f"field {f.name} is {limit}",
                                       "Use uint32.")


RULES = [NoTimestamps]
"""


def test_plugin_from_config(workdir: Path) -> None:
    case = copy_case(FIXTURES / "MAX_SIZE_GROWTH" / "fail" / "candidate", workdir / "c")
    (case / "my_rules.py").write_text(PLUGIN)
    (case / ".nanopb-mcpp-check.yaml").write_text(
        "plugins: ['my_rules:RULES']\noptions:\n  TEST_NO_UINT64: {type: uint64}\n"
    )
    rc, out = run(["lint", "-I", "."], case, workdir / "o.txt")
    sys.modules.pop("my_rules", None)
    assert rc == 0
    assert out.startswith("TEST_NO_UINT64 (warning): a.proto:8: field b is uint64. Use uint32.")


def test_plugin_from_entry_point(monkeypatch: pytest.MonkeyPatch, workdir: Path) -> None:
    from importlib import metadata

    (workdir / "ep_rules.py").write_text(PLUGIN)
    monkeypatch.syspath_prepend(str(workdir))
    ep = metadata.EntryPoint("mine", "ep_rules:NoTimestamps", "nanopb_mcpp.checker.rules")
    real = metadata.entry_points

    def fake(**kw: str) -> list[metadata.EntryPoint]:
        return [ep, *real(**kw)]

    monkeypatch.setattr(metadata, "entry_points", fake)
    ids = [r.id for r in all_rules()]
    sys.modules.pop("ep_rules", None)
    assert "TEST_NO_UINT64" in ids
    assert ids.count("BOUNDED") == 1


def test_plugin_errors(monkeypatch: pytest.MonkeyPatch) -> None:
    from nanopb_mcpp.checker import rules

    class Nameless(Rule):
        pass

    class Taken(Rule):
        id = "BOUNDED"

    for obj, message in (
        (Nameless, "has no id"),
        (Taken, "already taken"),
        (42, "expected a Rule"),
    ):
        monkeypatch.setattr(rules, "load_object", lambda spec, obj=obj: obj)
        with pytest.raises(TypeError, match=message):
            all_rules(["x:y"])


def test_rules_command(capsys: pytest.CaptureFixture[str]) -> None:
    from nanopb_mcpp.checker import cli

    assert cli.main(["rules", "--no-config"]) == 0
    out = capsys.readouterr().out
    assert "ENUM_SIZE_KEPT" in out
    assert all(r.category in Category for r in all_rules())
