# SPDX-License-Identifier: Zlib
"""Split the plugin parameter into generator parameters and nanopb options."""

from __future__ import annotations

import shlex
from collections.abc import Callable
from dataclasses import dataclass, field

from .errors import UserError

#: The generator's own parameters and their allowed values, default first.
#: A value of ``None`` stands for any string (a path).
PARAMETERS: dict[str, tuple[str, ...] | None] = {
    "enum_size": ("nanopb", "int"),
    "order": ("declared", "aligned"),
    "nanopb_dir": None,
}

# nanopb options that take a value, when nanopb is not loaded yet; the
# plugin checks the list against nanopb's own parser once it is.
NANOPB_VALUE_OPTIONS = frozenset(
    {
        "-x",
        "-e",
        "--extension",
        "-H",
        "--header-extension",
        "-S",
        "--source-extension",
        "-f",
        "--options-file",
        "-I",
        "--options-path",
        "--proto-path",
        "-D",
        "--output-dir",
        "-Q",
        "--generated-include-format",
        "-L",
        "--library-include-format",
        "-s",
        "--protoc-opt",
        "--custom-style",
    }
)


@dataclass
class Parameters:
    """Hold the parsed plugin parameter."""

    enum_size: str = "nanopb"
    order: str = "declared"
    nanopb_dir: str | None = None
    nanopb_args: list[str] = field(default_factory=list)


def split(parameter: str) -> list[str]:
    """Split a plugin parameter into tokens, as nanopb's own plugin does."""
    if "," not in parameter and " -" in parameter:
        # nanopb has traditionally accepted spaces as separators
        return shlex.split(parameter)
    lex = shlex.shlex(parameter)
    lex.whitespace_split = True
    lex.whitespace = ","
    lex.commenters = ""
    return list(lex)


def parse(
    parameter: str,
    takes_value: Callable[[str], bool] = lambda opt: opt in NANOPB_VALUE_OPTIONS,
) -> Parameters:
    """Parse `parameter`, the string given with ``--nanopb_mcpp_opt``.

    Tokens of the form ``key=value`` that are not the value of a nanopb
    option are generator parameters; everything else goes to nanopb.
    """
    out = Parameters()
    tokens = split(parameter)
    expect_value = False
    for token in tokens:
        if expect_value:
            out.nanopb_args.append(token)
            expect_value = False
            continue
        if token.startswith("-"):
            out.nanopb_args.append(token)
            name = token.split("=", 1)[0]
            # "-ffile" and "--options-file=file" carry their value
            if takes_value(name) and "=" not in token and not _attached(token, takes_value):
                expect_value = True
            continue
        key, sep, value = token.partition("=")
        if not sep:
            raise UserError(
                f"parameter '{token}': expected key=value, with key one of "
                f"{', '.join(PARAMETERS)}, or a nanopb option starting with '-'"
            )
        if key not in PARAMETERS:
            raise UserError(
                f"unknown parameter '{key}'; the parameters are {', '.join(PARAMETERS)}"
            )
        allowed = PARAMETERS[key]
        if allowed is not None and value not in allowed:
            raise UserError(
                f"parameter {key}={value}: the value must be one of {', '.join(allowed)}"
            )
        if allowed is None and not value:
            raise UserError(f"parameter {key}: the value must not be empty")
        setattr(out, key, value)
    if expect_value:
        raise UserError(f"nanopb option '{tokens[-1]}' needs a value")
    return out


def _attached(token: str, takes_value: Callable[[str], bool]) -> bool:
    """Return whether a short option carries its value, as in ``-Iproto``."""
    return len(token) > 2 and token[1] != "-" and takes_value(token[:2])
