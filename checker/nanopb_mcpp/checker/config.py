# SPDX-License-Identifier: Zlib
"""Read the checker configuration.

The configuration is read from ``.nanopb-mcpp-check.yaml`` or from the
table ``[tool.nanopb-mcpp-check]`` of ``pyproject.toml``, in the working
directory or the nearest parent that has one. Both hold the same keys::

    rules:                  # severity per rule; wildcards allowed
      ENUM_SIZE_KEPT: error
      STYLE_*: warning
    categories:             # severity of the rules of a category that are on
      source: warning       # by default; "off" turns the whole category off
    limits:
      max_encoded_size: 256 # turns MAX_SIZE on
      messages:             # per message limits
        pkg.Msg: 64
    target:                 # what the peers are built with
      short_enums: true     # nanopb C peers size enums by their values (ARM EABI)
      enum_size: nanopb     # the enum_size of nanopb-mcpp peers
      peers: [nanopb_c, mcpp]
    bounds:
      allow_increase: false # BOUNDS_KEPT accepts larger bounds
    field_types:
      strict: false         # FIELD_TYPE_KEPT rejects even compatible changes
    roots: [pkg.Msg]        # messages UNUSED_TYPE treats as used
    plugins: ["module:attr"]  # rules to load besides the entry points
    inputs:                 # defaults for the command line
      proto_paths: [proto]
      files: []
      options_files: []
      options_paths: []
    options:                # free-form options of plugin rules, per rule ID
      MY_RULE: {key: value}
"""

from __future__ import annotations

import fnmatch
import os
import tomllib
from dataclasses import dataclass, field
from typing import Any

import yaml

from .findings import Category, Severity

YAML_NAME = ".nanopb-mcpp-check.yaml"
TOML_TABLE = "nanopb-mcpp-check"

_KEYS = {
    "rules",
    "categories",
    "limits",
    "target",
    "bounds",
    "field_types",
    "roots",
    "plugins",
    "inputs",
    "options",
}
PEERS = ("nanopb_c", "mcpp")


class ConfigError(Exception):
    """Report an invalid configuration."""


@dataclass
class Config:
    """Hold the checker configuration."""

    rules: dict[str, Severity] = field(default_factory=dict)
    categories: dict[Category, Severity] = field(default_factory=dict)
    max_encoded_size: int | None = None
    message_limits: dict[str, int] = field(default_factory=dict)
    short_enums: bool = True
    enum_size: str = "nanopb"
    peers: tuple[str, ...] = PEERS
    allow_bound_increase: bool = False
    strict_field_types: bool = False
    roots: list[str] = field(default_factory=list)
    plugins: list[str] = field(default_factory=list)
    proto_paths: list[str] = field(default_factory=list)
    files: list[str] = field(default_factory=list)
    options_files: list[str] = field(default_factory=list)
    options_paths: list[str] = field(default_factory=list)
    rule_options: dict[str, dict[str, Any]] = field(default_factory=dict)
    path: str | None = None

    def severity_override(self, rule: str, category: Category) -> Severity | None:
        """Return the severity the configuration sets for a rule, if any.

        An exact rule ID wins over a wildcard, a longer wildcard over a
        shorter one, and a rule setting over a category setting.
        """
        if rule in self.rules:
            return self.rules[rule]
        matches = [p for p in self.rules if fnmatch.fnmatchcase(rule, p)]
        if matches:
            return self.rules[max(matches, key=len)]
        return None

    def category_severity(self, category: Category) -> Severity | None:
        return self.categories.get(category)


def _list(value: Any, key: str) -> list[str]:
    if value is None:
        return []
    if isinstance(value, str):
        return [value]
    if not isinstance(value, list) or not all(isinstance(v, str) for v in value):
        raise ConfigError(f"{key} must be a list of strings")
    return list(value)


def _table(value: Any, key: str) -> dict[str, Any]:
    if value is None:
        return {}
    if not isinstance(value, dict):
        raise ConfigError(f"{key} must be a table")
    return value


def from_dict(data: dict[str, Any], path: str | None = None) -> Config:
    """Return the configuration held in `data`."""
    unknown = set(data) - _KEYS
    if unknown:
        raise ConfigError(
            f"unknown configuration keys {', '.join(sorted(unknown))}; "
            f"allowed: {', '.join(sorted(_KEYS))}"
        )
    cfg = Config(path=path)
    try:
        for rule, sev in _table(data.get("rules"), "rules").items():
            cfg.rules[str(rule)] = Severity.parse(sev if sev is not False else "off")
        for cat, sev in _table(data.get("categories"), "categories").items():
            try:
                category = Category(str(cat))
            except ValueError:
                raise ConfigError(
                    f"unknown category '{cat}'; use {', '.join(c.value for c in Category)}"
                ) from None
            cfg.categories[category] = Severity.parse(sev if sev is not False else "off")
    except ValueError as e:
        raise ConfigError(str(e)) from e
    limits = _table(data.get("limits"), "limits")
    if "max_encoded_size" in limits:
        cfg.max_encoded_size = int(limits["max_encoded_size"])
    for msg, lim in _table(limits.get("messages"), "limits.messages").items():
        cfg.message_limits[str(msg)] = int(lim)
    target = _table(data.get("target"), "target")
    cfg.short_enums = bool(target.get("short_enums", True))
    cfg.enum_size = str(target.get("enum_size", "nanopb"))
    if cfg.enum_size not in ("int", "nanopb"):
        raise ConfigError("target.enum_size must be int or nanopb")
    peers = _list(target.get("peers", list(PEERS)), "target.peers")
    for p in peers:
        if p not in PEERS:
            raise ConfigError(f"unknown peer '{p}' in target.peers; use {', '.join(PEERS)}")
    cfg.peers = tuple(peers)
    cfg.allow_bound_increase = bool(_table(data.get("bounds"), "bounds").get("allow_increase"))
    cfg.strict_field_types = bool(_table(data.get("field_types"), "field_types").get("strict"))
    cfg.roots = _list(data.get("roots"), "roots")
    cfg.plugins = _list(data.get("plugins"), "plugins")
    inputs = _table(data.get("inputs"), "inputs")
    base = os.path.dirname(path) if path else ""

    def rel(paths: list[str]) -> list[str]:
        return [os.path.normpath(os.path.join(base, p)) if base else p for p in paths]

    cfg.proto_paths = rel(_list(inputs.get("proto_paths"), "inputs.proto_paths"))
    cfg.files = rel(_list(inputs.get("files"), "inputs.files"))
    cfg.options_files = rel(_list(inputs.get("options_files"), "inputs.options_files"))
    cfg.options_paths = rel(_list(inputs.get("options_paths"), "inputs.options_paths"))
    for rule, opts in _table(data.get("options"), "options").items():
        cfg.rule_options[str(rule)] = _table(opts, f"options.{rule}")
    return cfg


def read(path: str) -> Config:
    """Read the configuration file `path` (YAML, or a ``pyproject.toml``)."""
    try:
        if path.endswith(".toml"):
            with open(path, "rb") as fh:
                doc = tomllib.load(fh)
            data = doc.get("tool", {}).get(TOML_TABLE, {})
        else:
            with open(path, encoding="utf-8") as fh:
                data = yaml.safe_load(fh) or {}
    except (OSError, yaml.YAMLError, tomllib.TOMLDecodeError) as e:
        raise ConfigError(f"{path}: {e}") from e
    if not isinstance(data, dict):
        raise ConfigError(f"{path}: the configuration must be a mapping")
    try:
        return from_dict(data, os.path.relpath(path))
    except ConfigError as e:
        raise ConfigError(f"{path}: {e}") from e


def discover(start: str | None = None) -> str | None:
    """Return the nearest configuration file from `start` upwards, or None."""
    d = os.path.abspath(start or os.getcwd())
    while True:
        yml = os.path.join(d, YAML_NAME)
        if os.path.isfile(yml):
            return yml
        toml = os.path.join(d, "pyproject.toml")
        if os.path.isfile(toml):
            try:
                with open(toml, "rb") as fh:
                    if TOML_TABLE in tomllib.load(fh).get("tool", {}):
                        return toml
            except (OSError, tomllib.TOMLDecodeError):
                pass
        if os.path.isdir(os.path.join(d, ".git")):
            return None
        parent = os.path.dirname(d)
        if parent == d:
            return None
        d = parent
