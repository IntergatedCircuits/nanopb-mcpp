# SPDX-License-Identifier: Zlib
"""Describe a schema as nanopb sees it, independent of nanopb's own classes.

The adapter (`nanopb_mcpp.adapter`) builds these objects from nanopb's
generator model, so that the writers and the rule checker read the field
bounds, the allocation and the maximum encoded sizes nanopb computes without
depending on nanopb's internal classes themselves.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum


@dataclass(frozen=True)
class Location:
    """Point at a place in a source file; `line` and `column` count from 1, 0 if unknown."""

    file: str
    line: int = 0
    column: int = 0

    def __str__(self) -> str:
        if self.line:
            return f"{self.file}:{self.line}"
        return self.file


class Rules(Enum):
    """Name the cardinality of a field as nanopb stores it."""

    SINGULAR = "SINGULAR"
    OPTIONAL = "OPTIONAL"
    REPEATED = "REPEATED"
    FIXARRAY = "FIXARRAY"
    ONEOF = "ONEOF"
    REQUIRED = "REQUIRED"


class Kind(Enum):
    """Name the kind of value a field holds, as the C++ storage needs it."""

    SCALAR = "scalar"
    ENUM = "enum"
    STRING = "string"
    BYTES = "bytes"
    FIXED_BYTES = "fixed_bytes"
    MESSAGE = "message"


@dataclass(frozen=True)
class SizeTerm:
    """Refer to the maximum encoded size of a message, times `multiplier`."""

    multiplier: int
    message: str  # full proto name, without leading dot


@dataclass(frozen=True)
class SizeExpr:
    """Hold a maximum encoded size: a constant plus sizes of other messages.

    The size is `value`, plus each term, plus for each group in `maxes` the
    largest of its sizes (the members of a `oneof` whose sizes depend on
    other files).
    """

    value: int
    terms: tuple[SizeTerm, ...] = ()
    maxes: tuple[tuple[SizeExpr, ...], ...] = ()

    @property
    def is_constant(self) -> bool:
        return not self.terms and not self.maxes

    def upper_bound(self, known: dict[str, int]) -> int | None:
        """Return the size as a number, resolving terms through `known`."""
        total = self.value
        for t in self.terms:
            if t.message not in known:
                return None
            total += t.multiplier * known[t.message]
        for group in self.maxes:
            sizes = [a.upper_bound(known) for a in group]
            if any(s is None for s in sizes):
                return None
            total += max(s for s in sizes if s is not None)
        return total


@dataclass
class Comment:
    """Hold the comments of an element as `protoc` reports them."""

    leading: str = ""
    trailing: str = ""

    def text(self) -> str:
        parts = [p.strip("\n") for p in (self.leading, self.trailing) if p.strip()]
        return "\n".join(parts)


@dataclass
class EffectiveOptions:
    """Hold the nanopb options of an element after merging all sources.

    `explicit` names the options that differ from nanopb's defaults, as
    `name:value` strings, so that rejected options can be reported.
    """

    max_size: int | None = None
    max_length: int | None = None
    max_count: int | None = None
    int_size: int = 0
    enum_intsize: int = 0
    fixed_length: bool = False
    fixed_count: bool = False
    explicit: dict[str, str] = field(default_factory=dict)


@dataclass
class EnumValue:
    name: str
    number: int
    location: Location
    comment: Comment = field(default_factory=Comment)
    deprecated: bool = False


@dataclass
class EnumType:
    """Describe an enum type of the schema."""

    full_name: str  # pkg.Outer.Kind
    package: tuple[str, ...]
    local: tuple[str, ...]  # ("Outer", "Kind")
    file: str
    values: list[EnumValue]
    options: EffectiveOptions
    location: Location
    c_name: str = ""  # the name nanopb's C output uses
    comment: Comment = field(default_factory=Comment)
    deprecated: bool = False

    @property
    def has_negative(self) -> bool:
        return any(v.number < 0 for v in self.values)

    @property
    def min_value(self) -> int:
        return min(v.number for v in self.values)

    @property
    def max_value(self) -> int:
        return max(v.number for v in self.values)


@dataclass
class Field:
    """Describe a field as nanopb stores it."""

    name: str
    number: int
    message: str  # full name of the containing message
    proto_type: str  # descriptor type name in lower case: "int32", "string", "message", ...
    kind: Kind
    rules: Rules
    pbtype: str  # nanopb LTYPE name: "INT32", "UENUM", "STRING", "MESSAGE", ...
    ctype: str  # C type of one item for scalars ("int32_t", ...), "" otherwise
    allocation: str  # "STATIC", "CALLBACK" or "POINTER"
    options: EffectiveOptions
    location: Location
    type_name: str = ""  # full name of the message or enum type, without leading dot
    max_size: int | None = None  # string: characters without terminator; bytes: octets
    max_count: int | None = None
    oneof: str | None = None
    proto3_optional: bool = False
    encoded_size: SizeExpr | None = None
    comment: Comment = field(default_factory=Comment)
    deprecated: bool = False

    @property
    def is_repeated(self) -> bool:
        return self.rules in (Rules.REPEATED, Rules.FIXARRAY)


@dataclass
class Oneof:
    name: str
    fields: list[Field]
    location: Location
    comment: Comment = field(default_factory=Comment)


Member = Field | Oneof


@dataclass
class Message:
    """Describe a message type and its storage members in nanopb's order."""

    full_name: str
    package: tuple[str, ...]
    local: tuple[str, ...]
    file: str
    members: list[Member]
    location: Location
    c_name: str = ""
    map_entry: bool = False
    max_encoded_size: SizeExpr | None = None
    comment: Comment = field(default_factory=Comment)
    deprecated: bool = False
    options: EffectiveOptions = field(default_factory=EffectiveOptions)
    #: Options and location of each `oneof` the file declares, synthetic ones included.
    oneof_options: dict[str, tuple[EffectiveOptions, Location]] = field(default_factory=dict)

    def all_fields(self) -> list[Field]:
        """Return every field, `oneof` members included, in member order."""
        out: list[Field] = []
        for m in self.members:
            if isinstance(m, Oneof):
                out.extend(m.fields)
            else:
                out.append(m)
        return out

    def fields_by_number(self) -> list[Field]:
        return sorted(self.all_fields(), key=lambda f: f.number)

    def oneofs(self) -> list[Oneof]:
        return [m for m in self.members if isinstance(m, Oneof)]

    def dependencies(self) -> list[str]:
        """Return the full names of the message types this one stores."""
        return [f.type_name for f in self.all_fields() if f.kind is Kind.MESSAGE]


@dataclass
class OptionsEntry:
    """Hold one line of a nanopb `.options` file."""

    mask: str
    text: str
    location: Location
    matched: bool = False


@dataclass
class File:
    """Describe one `.proto` file with the types nanopb generates for it."""

    name: str
    package: str
    syntax: str
    dependencies: list[str]
    public_dependencies: list[str]
    messages: list[Message]  # in nanopb's order, submessages not sorted first
    enums: list[EnumType]
    location: Location
    options_file: str | None = None
    options_entries: list[OptionsEntry] = field(default_factory=list)
    options: EffectiveOptions = field(default_factory=EffectiveOptions)

    @property
    def package_parts(self) -> tuple[str, ...]:
        return tuple(self.package.split(".")) if self.package else ()


@dataclass
class Schema:
    """Hold every file of a request and lookups across them."""

    files: dict[str, File]
    messages: dict[str, Message] = field(default_factory=dict)
    enums: dict[str, EnumType] = field(default_factory=dict)

    def index(self) -> None:
        self.messages = {}
        self.enums = {}
        for f in self.files.values():
            for m in f.messages:
                self.messages[m.full_name] = m
            for e in f.enums:
                self.enums[e.full_name] = e
