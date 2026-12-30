# SPDX-License-Identifier: Zlib
"""Name the C++ entities of the generated code."""

from __future__ import annotations

import re

from .model import EnumType, Message, Schema

#: Words that protoc's C++ generator renames with a trailing underscore
#: (``kKeywordList`` in ``src/google/protobuf/compiler/cpp/helpers.cc``):
#: the list of protoc 3.21 plus the C++20 keywords that later releases add.
CPP_KEYWORDS = frozenset(
    [
        "NULL",
        "alignas",
        "alignof",
        "and",
        "and_eq",
        "asm",
        "auto",
        "bitand",
        "bitor",
        "bool",
        "break",
        "case",
        "catch",
        "char",
        "class",
        "compl",
        "const",
        "constexpr",
        "const_cast",
        "continue",
        "decltype",
        "default",
        "delete",
        "do",
        "double",
        "dynamic_cast",
        "else",
        "enum",
        "explicit",
        "export",
        "extern",
        "false",
        "float",
        "for",
        "friend",
        "goto",
        "if",
        "inline",
        "int",
        "long",
        "mutable",
        "namespace",
        "new",
        "noexcept",
        "not",
        "not_eq",
        "nullptr",
        "operator",
        "or",
        "or_eq",
        "private",
        "protected",
        "public",
        "register",
        "reinterpret_cast",
        "return",
        "short",
        "signed",
        "sizeof",
        "static",
        "static_assert",
        "static_cast",
        "struct",
        "switch",
        "template",
        "this",
        "thread_local",
        "throw",
        "true",
        "try",
        "typedef",
        "typeid",
        "typename",
        "union",
        "unsigned",
        "using",
        "virtual",
        "void",
        "volatile",
        "wchar_t",
        "while",
        "xor",
        "xor_eq",
        "char8_t",
        "char16_t",
        "char32_t",
        "concept",
        "consteval",
        "constinit",
        "co_await",
        "co_return",
        "co_yield",
        "requires",
    ]
)

#: Macros of common C libraries and of Zephyr that break code using them as
#: names. The generator renames them as it renames keywords; the rule checker
#: warns about them.
COMMON_MACROS = frozenset(
    [
        "EOF",
        "NULL",
        "DEBUG",
        "ERROR",
        "TRUE",
        "FALSE",
        "BIT",
        "BIT_MASK",
        "MIN",
        "MAX",
        "min",
        "max",
        "ABS",
        "CONTAINER_OF",
        "ARRAY_SIZE",
        "errno",
        "stdin",
        "stdout",
        "stderr",
        "assert",
        "offsetof",
        "major",
        "minor",
        "linux",
        "unix",
        "UINT8_MAX",
        "INT8_MAX",
        "UINT16_MAX",
        "INT16_MAX",
        "UINT32_MAX",
        "INT32_MAX",
        "INT32_MIN",
    ]
)


#: Names that every generated struct and oneof class declares itself,
#: public or private.
MESSAGE_RESERVED = frozenset(["field_number", "max_encoded_size", "NANOPB_MCPP_DESCRIPTOR"])
ONEOF_RESERVED = frozenset(["which", "reset", "Case", "Members", "which_", "u_"])

_IDENT = re.compile(r"[A-Za-z][A-Za-z0-9_]*")


def ident(name: str) -> str:
    """Return `name` as a C++ identifier: keywords and common macros get a trailing `_`."""
    return name + "_" if name in CPP_KEYWORDS or name in COMMON_MACROS else name


def camel(name: str) -> str:
    """Return `name` in upper camel case, as protoc's ``UnderscoresToCamelCase()``."""
    out = []
    cap = True
    for c in name:
        if c == "_":
            cap = True
        elif c.isdigit():
            out.append(c)
            cap = True
        elif cap:
            out.append(c.upper())
            cap = False
        else:
            out.append(c)
    return "".join(out)


def upper_snake(name: str) -> str:
    """Return a CamelCase name in UPPER_SNAKE_CASE, as the protobuf style guide derives prefixes."""
    s = re.sub(r"([a-z0-9])([A-Z])", r"\1_\2", name)
    s = re.sub(r"([A-Z]+)([A-Z][a-z])", r"\1_\2", s)
    return s.upper()


def oneof_class(name: str) -> str:
    """Return the name of the class that holds a oneof: the oneof's name in PascalCase."""
    return ident(camel(name))


def enum_prefix(e: EnumType) -> str:
    """Return the prefix that the enum's values drop: its name in upper snake case and `_`."""
    return upper_snake(e.local[-1]) + "_"


def enum_prefix_blocker(e: EnumType) -> str | None:
    """Return the first value name of `e` that keeps the enum from dropping its prefix.

    That is a value without the prefix, or one whose stripped name is not a
    valid identifier or equals another stripped name once keywords and
    macros are renamed. `None` if the prefix is dropped.
    """
    prefix = enum_prefix(e)
    seen: set[str] = set()
    for v in e.values:
        if not v.name.startswith(prefix):
            return v.name
        stripped = v.name[len(prefix) :]
        if not _IDENT.fullmatch(stripped) or ident(stripped) in seen:
            return v.name
        seen.add(ident(stripped))
    return None


def enum_value_names(e: EnumType) -> list[str]:
    """Return the C++ names of the values of `e`, in the order of `e.values`.

    The prefix of `enum_prefix()` is dropped when every value has it and the
    stripped names are valid identifiers that differ from each other; else
    every value keeps its name, so that one enum does not mix both forms.
    Keywords and common macros get a trailing `_` either way.
    """
    if enum_prefix_blocker(e) is None:
        prefix = enum_prefix(e)
        return [ident(v.name[len(prefix) :]) for v in e.values]
    return [ident(v.name) for v in e.values]


#: The namespace of a package that holds the nested types of a file defined flat.
DETAIL = "nanopb_mcpp_detail"


class CppNames:
    """Map the full proto names of a schema to C++ names."""

    def __init__(self, schema: Schema) -> None:
        self.schema = schema

    @staticmethod
    def namespace(package: tuple[str, ...]) -> str:
        """Return the namespace of `package` without leading `::`, empty for none."""
        return "::".join(ident(p) for p in package)

    def _type(self, full_name: str) -> Message | EnumType:
        t: Message | EnumType | None = self.schema.messages.get(full_name)
        if t is None:
            t = self.schema.enums.get(full_name)
        if t is None:
            raise KeyError(full_name)
        return t

    def local(self, full_name: str) -> str:
        """Return the name of a type inside its namespace, nested as `Outer::Inner`."""
        return "::".join(ident(p) for p in self._type(full_name).local)

    def flat(self, full_name: str) -> str:
        """Return the name of a type flattened as nanopb does, `Outer_Inner`."""
        return "_".join(ident(p) for p in self._type(full_name).local)

    def qualified(self, full_name: str) -> str:
        """Return the fully qualified C++ name of a message or enum type."""
        ns = self.namespace(self._type(full_name).package)
        return "::" + (ns + "::" if ns else "") + self.local(full_name)
