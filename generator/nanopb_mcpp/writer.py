# SPDX-License-Identifier: Zlib
"""Write `<name>.pb.hpp` and `<name>.pb.cpp` for one file of the schema.

The header holds a struct per message with public members of the runtime's
member types, an `enum class` per enum, a class per oneof, the maximum
encoded sizes and field numbers, and the specializations the runtime's free
functions use: the descriptor lookup, the message traits and the enum
tables. The source holds the nanopb descriptors and the layout checks.

Nested messages and enums are nested structs and enums. When the messages of
a file cannot be defined in an order in which every member type is complete
(a message uses a type nested in another message that uses the first one),
the nested types of the file are defined flat, in the namespace
`nanopb_mcpp_detail` of the package, and named inside their parent with an
alias.
"""

from __future__ import annotations

import os
from dataclasses import dataclass, field

from . import __version__
from .model import Comment, EnumType, Field, File, Kind, Message, Oneof, Rules, Schema, SizeExpr
from .naming import DETAIL, CppNames, enum_value_names, ident, oneof_class
from .validate import enum_base

_SCALAR_TYPES = {
    "bool": ("bool", 1),
    "float": ("float", 4),
    "double": ("double", 8),
    "int8_t": ("std::int8_t", 1),
    "uint8_t": ("std::uint8_t", 1),
    "int16_t": ("std::int16_t", 2),
    "uint16_t": ("std::uint16_t", 2),
    "int32_t": ("std::int32_t", 4),
    "uint32_t": ("std::uint32_t", 4),
    "int64_t": ("std::int64_t", 8),
    "uint64_t": ("std::uint64_t", 8),
}
_PB_SIZE_ALIGN = 2  # pb_size_t is uint_least16_t unless PB_FIELD_32BIT
_PB_SIZE_ALIGN_MAX = 4  # the largest alignment of pb_size_t: uint32_t with PB_FIELD_32BIT

#: Files that nanopb never includes and that have no C++ output.
EXCLUDED_IMPORTS = ("nanopb.proto", "google/protobuf/descriptor.proto")

DESC = "NANOPB_MCPP_DESCRIPTOR"
NPB = "::nanopb"
NPB_HEAD = "nanopb"
RT = "::nanopb::mcpp_detail"


def output_stem(proto_name: str) -> str:
    return os.path.splitext(proto_name)[0]


def doc_lines(comment: Comment, indent: str) -> list[str]:
    """Return `comment` as a Doxygen comment block, or nothing."""
    text = comment.text()
    if not text.strip():
        return []
    lines = [ln.rstrip() for ln in text.split("\n")]
    while lines and not lines[-1]:
        lines.pop()
    while lines and not lines[0]:
        lines.pop(0)
    common = min((len(ln) - len(ln.lstrip(" ")) for ln in lines if ln.strip()), default=0)
    lines = [ln[common:].replace("*/", "* /") for ln in lines]
    if len(lines) == 1:
        return [f"{indent}/** {lines[0]} */"]
    out = [f"{indent}/**"]
    out += [f"{indent} * {ln}".rstrip() for ln in lines]
    out.append(f"{indent} */")
    return out


def _deprecated(flag: bool) -> str:
    return "[[deprecated]] " if flag else ""


@dataclass
class _Node:
    """A message or enum of the file, with the messages and enums nested in it."""

    full_name: str
    message: Message | None = None
    enum: EnumType | None = None
    children: list[_Node] = field(default_factory=list)


class _NoOrderError(Exception):
    """Raised when nested types cannot be ordered so that each member type is complete."""


class FileWriter:
    """Write the header and the source for one `.proto` file."""

    def __init__(
        self,
        schema: Schema,
        file: File,
        enum_size: str = "nanopb",
        order: str = "declared",
        exclude: tuple[str, ...] = (),
    ) -> None:
        self.schema = schema
        self.file = file
        self.enum_size = enum_size
        self.order = order
        self.exclude = exclude
        self.names = CppNames(schema)
        self.h: list[str] = []
        self.cc: list[str] = []
        self.ns = CppNames.namespace(file.package_parts)
        self._align: dict[str, int] = {}
        self._normalize: dict[str, bool] = {}
        self.roots = self._tree()
        try:
            self._ordered = self._order(self.roots)
            self.flat = False
        except _NoOrderError:
            self.flat = True

    # --- names ----------------------------------------------------------------

    def _in_file(self, full_name: str) -> bool:
        t: Message | EnumType | None = self.schema.messages.get(full_name)
        if t is None:
            t = self.schema.enums.get(full_name)
        return t is not None and t.file == self.file.name

    def _nested(self, full_name: str) -> bool:
        t: Message | EnumType | None = self.schema.messages.get(full_name)
        if t is None:
            t = self.schema.enums.get(full_name)
        return t is not None and len(t.local) > 1

    def q(self, full_name: str) -> str:
        """Return the qualified C++ name of a type, as this file's code refers to it."""
        if self.flat and self._in_file(full_name) and self._nested(full_name):
            ns = "::" + self.ns if self.ns else ""
            return f"{ns}::{DETAIL}::{self.names.flat(full_name)}"
        return self.names.qualified(full_name)

    def is_map(self, f: Field) -> bool:
        sub = self.schema.messages.get(f.type_name) if f.kind is Kind.MESSAGE else None
        return sub is not None and sub.map_entry

    def map_fields(self, f: Field) -> tuple[Field, Field]:
        entry = self.schema.messages[f.type_name]
        key = next(x for x in entry.all_fields() if x.number == 1)
        value = next(x for x in entry.all_fields() if x.number == 2)
        return key, value

    # --- types ----------------------------------------------------------------

    def enum_type(self, e: EnumType) -> tuple[str, int]:
        bits, signed = enum_base(e, self.enum_size)
        if self.enum_size == "int":
            return "int", 4
        return f"std::{'' if signed else 'u'}int{bits}_t", bits // 8

    def item(self, f: Field) -> tuple[str, int]:
        """Return the C++ type of one item of field `f` and its alignment."""
        if f.kind is Kind.ENUM:
            e = self.schema.enums.get(f.type_name)
            align = self.enum_type(e)[1] if e is not None else 4
            return self.q(f.type_name), align
        if f.kind is Kind.MESSAGE:
            return self.q(f.type_name), self.msg_align(f.type_name)
        if f.kind is Kind.SCALAR:
            return _SCALAR_TYPES[f.ctype]
        assert f.max_size is not None
        if f.kind is Kind.STRING:
            return f"{NPB}::inplace_string<{f.max_size}>", 1
        if f.kind is Kind.BYTES:
            return f"{NPB}::inplace_bytes<{f.max_size}>", _PB_SIZE_ALIGN
        if f.kind is Kind.FIXED_BYTES:
            return f"std::array<std::uint8_t, {f.max_size}>", 1
        raise AssertionError(f.kind)

    def member(self, f: Field) -> tuple[str, int]:
        """Return the C++ type of the member that holds field `f` and its alignment."""
        if f.rules is Rules.REPEATED and self.is_map(f):
            key, value = self.map_fields(f)
            kt, ka = self.item(key)
            vt, va = self.item(value)
            return f"{NPB}::inplace_map<{kt}, {vt}, {f.max_count}>", max(ka, va, _PB_SIZE_ALIGN)
        t, a = self.item(f)
        if f.rules is Rules.REPEATED:
            return f"{NPB}::inplace_vector<{t}, {f.max_count}>", max(a, _PB_SIZE_ALIGN)
        if f.rules is Rules.FIXARRAY:
            return f"std::array<{t}, {f.max_count}>", a
        if f.rules is Rules.OPTIONAL:
            return f"{NPB}::optional<{t}>", a
        return t, a

    def item_align(self, f: Field) -> int:
        """Return the alignment of one item of `f`, also for fields without a bound."""
        if f.kind is Kind.BYTES:
            return _PB_SIZE_ALIGN
        if f.kind in (Kind.STRING, Kind.FIXED_BYTES):
            return 1
        return self.item(f)[1]

    def oneof_align(self, o: Oneof) -> int:
        return max([_PB_SIZE_ALIGN] + [self.item_align(x) for x in o.fields])

    def msg_align(self, full_name: str) -> int:
        """Estimate the alignment of a message, to order the members that hold it."""
        if full_name in self._align:
            return self._align[full_name]
        m = self.schema.messages.get(full_name)
        if m is None:
            return 8
        self._align[full_name] = 8  # recursion guard
        aligns = [1]
        for member in m.members:
            if isinstance(member, Oneof):
                aligns.append(self.oneof_align(member))
            else:
                a = self.item_align(member)
                if member.rules is Rules.REPEATED:
                    a = max(a, _PB_SIZE_ALIGN)
                if member.kind is Kind.MESSAGE and self.is_map(member):
                    key, value = self.map_fields(member)
                    a = max(_PB_SIZE_ALIGN, self.item_align(key), self.item_align(value))
                aligns.append(a)
        self._align[full_name] = max(aligns)
        return self._align[full_name]

    def members(self, msg: Message) -> list[Field | Oneof]:
        """Return the members of `msg` in the order of the struct."""
        members = list(msg.members)
        if self.order == "aligned":
            # descending alignment leaves no padding between members
            def align(m: Field | Oneof) -> int:
                return self.oneof_align(m) if isinstance(m, Oneof) else self.member(m)[1]

            members.sort(key=lambda m: -align(m))  # stable otherwise
        return members

    def size_expr(self, size: SizeExpr) -> str:
        parts: list[str] = []
        if size.value or (not size.terms and not size.maxes):
            parts.append(str(size.value))
        for t in size.terms:
            ref = f"{self.q(t.message)}::max_encoded_size"
            parts.append(ref if t.multiplier == 1 else f"{t.multiplier} * {ref}")
        for group in size.maxes:
            parts.append(f"{RT}::size_max({', '.join(self.size_expr(g) for g in group)})")
        return " + ".join(parts)

    @staticmethod
    def may_overflow(f: Field) -> bool:
        """Return whether nanopb may decode more octets than the bound into an item of `f`.

        nanopb checks an item of a repeated `bytes` field against the item
        size, padding included. `pb_size_t` is aligned to 2 or 4 octets, so a
        bound that is a multiple of 4 leaves no padding.
        """
        return (
            f.kind is Kind.BYTES
            and f.is_repeated
            and f.max_size is not None
            and f.max_size % _PB_SIZE_ALIGN_MAX != 0
        )

    def needs_normalize(self, full_name: str) -> bool:
        """Return whether a decoded message needs `normalize()`, for itself or a message it stores.

        It does if it holds a map, whose duplicate keys are removed, or a
        repeated `bytes` field whose items may exceed their bound.
        """
        if full_name in self._normalize:
            return self._normalize[full_name]
        self._normalize[full_name] = False  # recursion guard
        m = self.schema.messages.get(full_name)
        found = False
        if m is not None:
            for f in m.all_fields():
                if self.may_overflow(f):
                    found = True
                    break
                if f.kind is not Kind.MESSAGE:
                    continue
                if self.is_map(f) or self.needs_normalize(f.type_name):
                    found = True
                    break
        self._normalize[full_name] = found
        return found

    # --- order of the definitions ---------------------------------------------

    def _tree(self) -> list[_Node]:
        """Return the messages and enums of the file as a tree of nesting."""
        nodes: dict[tuple[str, ...], _Node] = {}
        roots: list[_Node] = []
        items: list[Message | EnumType] = [*self.file.enums]
        items += [m for m in self.file.messages if not m.map_entry]
        items.sort(key=lambda t: len(t.local))
        for t in items:
            node = _Node(t.full_name)
            if isinstance(t, Message):
                node.message = t
            else:
                node.enum = t
            nodes[t.local] = node
            parent = nodes.get(t.local[:-1])
            (parent.children if parent is not None else roots).append(node)
        return roots

    def _deps(self, msg: Message) -> list[str]:
        """Return the types of this file that the members of `msg` need complete."""
        out: list[str] = []
        for f in msg.all_fields():
            types = [f]
            if f.kind is Kind.MESSAGE and self.is_map(f):
                types = list(self.map_fields(f))
            for x in types:
                if x.kind in (Kind.MESSAGE, Kind.ENUM) and self._in_file(x.type_name):
                    out.append(x.type_name)
        return out

    def _order(self, siblings: list[_Node]) -> list[_Node]:
        """Order every group of siblings so that each type precedes its users.

        Raises `_NoOrderError` if a group has a cycle.
        """
        local: dict[str, tuple[str, ...]] = {}
        types: list[Message | EnumType] = [*self.file.enums, *self.file.messages]
        for t in types:
            local[t.full_name] = t.local

        def order(group: list[_Node]) -> list[_Node]:
            enums = [n for n in group if n.enum is not None]
            msgs = [n for n in group if n.message is not None]
            index = {local[n.full_name]: n for n in msgs}
            depth = len(local[group[0].full_name]) if group else 0
            before: dict[str, set[str]] = {n.full_name: set() for n in msgs}
            for n in msgs:
                for sub in self._subtree(n):
                    assert sub.message is not None
                    for dep in self._deps(sub.message):
                        path = local[dep]
                        mine = local[n.full_name]
                        if path[: depth - 1] != mine[: depth - 1] or len(path) < depth:
                            continue  # not below the parent of this group
                        head = index.get(path[:depth])
                        if head is not None and head is not n:
                            before[n.full_name].add(head.full_name)
            out: list[_Node] = []
            done: set[str] = set()
            pending = list(msgs)
            while pending:
                for n in pending:
                    if before[n.full_name] <= done:
                        break
                else:
                    raise _NoOrderError()
                pending.remove(n)
                done.add(n.full_name)
                out.append(n)
            for n in out:
                n.children = order(n.children)
            return enums + out

        return order(siblings)

    def _subtree(self, node: _Node) -> list[_Node]:
        out = [node] if node.message is not None else []
        for c in node.children:
            out += self._subtree(c)
        return out

    def sorted_messages(self) -> list[Message]:
        """Return the messages so that each follows the ones it stores, as nanopb sorts them."""
        remaining = [m for m in self.file.messages if not m.map_entry]
        names = {m.full_name for m in remaining}
        out: list[Message] = []
        while remaining:
            for m in remaining:
                deps = {d for d in self._deps(m) if d in self.schema.messages}
                if not names.intersection(deps):
                    break
            else:
                m = remaining[0]
            remaining.remove(m)
            names.discard(m.full_name)
            out.append(m)
        return out

    # --- enums ----------------------------------------------------------------

    def enum(self, e: EnumType, name: str, indent: str) -> None:
        base, _ = self.enum_type(e)
        w = self.wh
        self.h.extend(doc_lines(e.comment, indent))
        w(f"{indent}enum class {_deprecated(e.deprecated)}{name} : {base}")
        w(f"{indent}{{")
        for v, cname in zip(e.values, enum_value_names(e), strict=True):
            self.h.extend(doc_lines(v.comment, indent + "    "))
            attr = " [[deprecated]]" if v.deprecated else ""
            w(f"{indent}    {cname}{attr} = {v.number},")
        w(f"{indent}}};")

    def enum_traits(self, e: EnumType) -> None:
        q = self.q(e.full_name)
        names = enum_value_names(e)
        w = self.wh
        w("template <>")
        w(f"struct {NPB_HEAD}::mcpp_detail::enum_traits<{q}>")
        w("{")
        w(f"    using E = {q};")
        w("    static constexpr bool defined = true;")
        w(f"    static constexpr {RT}::enum_entry<E> entries[] = {{")
        for v, cname in zip(e.values, names, strict=True):
            w(f'        {{E::{cname}, "{v.name}"}},')
        w("    };")
        distinct: list[tuple[int, str]] = []
        seen: set[int] = set()
        for v, cname in zip(e.values, names, strict=True):
            if v.number not in seen:
                seen.add(v.number)
                distinct.append((v.number, cname))
        w(f"    static constexpr E values[] = {{{', '.join('E::' + n for _, n in distinct)}}};")
        numbers = sorted(seen)
        contiguous = numbers[-1] - numbers[0] == len(numbers) - 1
        lo = min(distinct)[1]
        hi = max(distinct)[1]
        w(f"    static constexpr bool contiguous = {'true' if contiguous else 'false'};")
        w(f"    static constexpr E min = E::{lo};")
        w(f"    static constexpr E max = E::{hi};")
        w("};")
        w()

    # --- oneofs ---------------------------------------------------------------

    def oneof(self, o: Oneof, indent: str) -> None:
        cls = oneof_class(o.name)
        w = self.wh
        i = indent
        self.h.extend(doc_lines(o.comment, i))
        w(f"{i}class {cls}")
        w(f"{i}{{")
        w(f"{i}  public:")
        w(f"{i}    /** Name the member that is set, or `none`. */")
        w(f"{i}    enum class Case : pb_size_t")
        w(f"{i}    {{")
        w(f"{i}        none = 0,")
        for x in o.fields:
            attr = " [[deprecated]]" if x.deprecated else ""
            w(f"{i}        {ident(x.name)}{attr} = {x.number},")
        w(f"{i}    }};")
        w()
        w(f"{i}    /** Return the member that is set, or `Case::none`. */")
        w(f"{i}    [[nodiscard]] constexpr Case which() const noexcept {{ return which_; }}")
        for x in o.fields:
            t, _ = self.item(x)
            a = ident(x.name)
            dep = _deprecated(x.deprecated)
            u = f"u_.m_{x.name}"
            w()
            doc = doc_lines(x.comment, i + "    ")
            self.h.extend(
                doc or [f"{i}    /** Return member `{x.name}` if it is set, else `nullptr`. */"]
            )
            w(f"{i}    {dep}[[nodiscard]] constexpr {t}* {a}() noexcept")
            w(f"{i}    {{")
            w(f"{i}        return which_ == Case::{a} ? &{u} : nullptr;")
            w(f"{i}    }}")
            w(f"{i}    /** Return member `{x.name}` if it is set, else `nullptr`. */")
            w(f"{i}    {dep}[[nodiscard]] constexpr const {t}* {a}() const noexcept")
            w(f"{i}    {{")
            w(f"{i}        return which_ == Case::{a} ? &{u} : nullptr;")
            w(f"{i}    }}")
            w(f"{i}    /** Set member `{x.name}`, zero, and return it. */")
            w(f"{i}    {dep}constexpr {t}& emplace_{x.name}() noexcept")
            w(f"{i}    {{")
            w(f"{i}        std::construct_at(&{u});")
            w(f"{i}        which_ = Case::{a};")
            w(f"{i}        return {u};")
            w(f"{i}    }}")
        w()
        w(f"{i}    /** Set no member. */")
        w(f"{i}    constexpr void reset() noexcept {{ which_ = Case::none; }}")
        w()
        w(f"{i}    /** Compare the member that is set. */")
        w(f"{i}    friend constexpr bool operator==(const {cls}& a, const {cls}& b) noexcept")
        w(f"{i}    {{")
        w(f"{i}        if (a.which_ != b.which_)")
        w(f"{i}        {{")
        w(f"{i}            return false;")
        w(f"{i}        }}")
        w(f"{i}        switch (a.which_)")
        w(f"{i}        {{")
        for x in o.fields:
            w(f"{i}        case Case::{ident(x.name)}:")
            w(f"{i}            return a.u_.m_{x.name} == b.u_.m_{x.name};")
        w(f"{i}        default:")
        w(f"{i}            return true;")
        w(f"{i}        }}")
        w(f"{i}    }}")
        w()
        w(f"{i}  private:")
        w(f"{i}    friend struct {RT}::access;")
        w(f"{i}    union Members")
        w(f"{i}    {{")
        w(f"{i}        constexpr Members() noexcept")
        w(f"{i}            : none{{}}")
        w(f"{i}        {{}}")
        w(f"{i}        char none;")
        for x in o.fields:
            t, _ = self.item(x)
            w(f"{i}        {t} m_{x.name};")
        w(f"{i}    }};")
        w(f"{i}    Case which_{{}};")
        w(f"{i}    Members u_{{}};")
        w(f"{i}}};")
        w()

    # --- messages -------------------------------------------------------------

    def struct(self, node: _Node, name: str, indent: str) -> None:
        msg = node.message
        assert msg is not None
        w = self.wh
        i = indent
        self.h.extend(doc_lines(msg.comment, i))
        w(f"{i}struct {_deprecated(msg.deprecated)}{name}")
        w(f"{i}{{")
        inner = i + "    "
        if self.flat:
            for c in node.children:
                t = c.message or c.enum
                assert t is not None
                w(
                    f"{inner}using {ident(t.local[-1])} {_deprecated(t.deprecated)}= {self.q(t.full_name)};"
                )
            if node.children:
                w()
        else:
            for c in node.children:
                if c.enum is not None:
                    self.enum(c.enum, ident(c.enum.local[-1]), inner)
                    w()
                else:
                    assert c.message is not None
                    self.struct(c, ident(c.message.local[-1]), inner)
        for o in msg.oneofs():
            self.oneof(o, inner)
        for m in self.members(msg):
            if isinstance(m, Oneof):
                w(f"{inner}{oneof_class(m.name)} {ident(m.name)}{{}};")
            else:
                self.h.extend(doc_lines(m.comment, inner))
                mt, _ = self.member(m)
                w(f"{inner}{_deprecated(m.deprecated)}{mt} {ident(m.name)}{{}};")
        w()
        if msg.max_encoded_size is not None:
            w(f"{inner}/** The largest encoding of the message, in octets. */")
            w(
                f"{inner}static constexpr std::size_t max_encoded_size = "
                f"{self.size_expr(msg.max_encoded_size)};"
            )
        w(f"{inner}/** The field numbers. */")
        fields = msg.all_fields()
        if fields:
            w(f"{inner}struct field_number")
            w(f"{inner}{{")
            for f in fields:
                w(f"{inner}    static constexpr std::uint32_t {ident(f.name)} = {f.number};")
            w(f"{inner}}};")
        else:
            w(f"{inner}struct field_number")
            w(f"{inner}{{}};")
        w()
        w(f"{inner}/** Compare every member. */")
        w(
            f"{inner}friend constexpr bool operator==(const {name}&, const {name}&) noexcept = default;"
        )
        w()
        w(f"{i}  private:")
        w(f"{inner}friend struct {NPB}::MessageDescriptor<{name}>;")
        w(f"{inner}static const pb_msgdesc_t {DESC};")
        w(f"{i}}};")
        w()

    def traits(self, msg: Message) -> None:
        q = self.q(msg.full_name)
        w = self.wh
        w("template <>")
        w(f"struct {NPB_HEAD}::MessageDescriptor<{q}>")
        w("{")
        w(f"    static constexpr const pb_msgdesc_t* fields() noexcept {{ return &{q}::{DESC}; }}")
        w("};")
        w("template <>")
        w(f"struct {NPB_HEAD}::mcpp_detail::message_traits<{q}>")
        w("{")
        w("    static constexpr bool is_message = true;")
        body = self.normalize_body(msg)
        if body:
            w(f"    static constexpr bool normalize({q}& m) noexcept")
            w("    {")
            for line in body:
                w(f"        {line}")
            w("        return true;")
            w("    }")
        else:
            w(f"    static constexpr bool normalize({q}& /*m*/) noexcept {{ return true; }}")
        w("};")
        w()

    def normalize_body(self, msg: Message) -> list[str]:
        """Return the statements of `normalize()` for `msg`, before its final `return true;`.

        They keep the last entry per key in the maps of `msg` and return
        `false` when an item of a repeated `bytes` field exceeds its bound,
        in `msg` or in a message it stores.
        """
        out: list[str] = []

        def check(call: str, indent: str = "") -> None:
            out.append(f"{indent}if (!{call})")
            out.append(f"{indent}{{")
            out.append(f"{indent}    return false;")
            out.append(f"{indent}}}")

        def sub(full_name: str) -> str:
            return f"{RT}::message_traits<{self.q(full_name)}>::normalize"

        for member in msg.members:
            if isinstance(member, Oneof):
                for x in member.fields:
                    if x.kind is Kind.MESSAGE and self.needs_normalize(x.type_name):
                        out.append(f"if (auto* p = m.{ident(member.name)}.{ident(x.name)}())")
                        out.append("{")
                        check(f"{sub(x.type_name)}(*p)", "    ")
                        out.append("}")
                continue
            f = member
            a = ident(f.name)
            if self.may_overflow(f):
                check(f"{RT}::repeated_bytes_fit(m.{a})")
                continue
            if f.kind is not Kind.MESSAGE:
                continue
            if self.is_map(f):
                # every decoded value is checked, also one that a later entry
                # of its key replaces, as nanopb fails on any value over a bound
                _, value = self.map_fields(f)
                if value.kind is Kind.MESSAGE and self.needs_normalize(value.type_name):
                    out.append(f"for (auto& e : m.{a})")
                    out.append("{")
                    check(f"{sub(value.type_name)}(e.value())", "    ")
                    out.append("}")
                out.append(f"{RT}::access::keep_last_of_each_key(m.{a});")
            elif self.needs_normalize(f.type_name):
                if f.rules is Rules.OPTIONAL:
                    out.append(f"if (m.{a})")
                    out.append("{")
                    check(f"{sub(f.type_name)}(*m.{a})", "    ")
                    out.append("}")
                elif f.is_repeated:
                    out.append(f"for (auto& x : m.{a})")
                    out.append("{")
                    check(f"{sub(f.type_name)}(x)", "    ")
                    out.append("}")
                else:
                    check(f"{sub(f.type_name)}(m.{a})")
        return out

    # --- descriptors (source) -------------------------------------------------

    def field_desc(self, f: Field, cls: str) -> str:
        rules = f.rules
        type_expr = f"PB_ATYPE_STATIC | PB_HTYPE_{rules.value} | PB_LTYPE_MAP_{f.pbtype}"
        tag = str(f.number)
        if rules is Rules.ONEOF:
            assert f.oneof is not None
            o = ident(f.oneof)
            item, _ = self.item(f)
            return (
                f"{RT}::oneof_field<decltype({cls}::{o}), {item}>({tag}, {type_expr}, "
                f"offsetof({cls}, {o}))"
            )
        a = ident(f.name)
        if rules is Rules.OPTIONAL:
            helper = "optional_field"
        elif rules is Rules.REPEATED:
            helper = "map_field" if self.is_map(f) else "repeated_field"
        elif rules is Rules.FIXARRAY:
            helper = "fixed_array_field"
        else:
            helper = "single_field"
        return f"{RT}::{helper}<decltype({cls}::{a})>({tag}, {type_expr}, offsetof({cls}, {a}))"

    def entry_desc(self, f: Field) -> str:
        return f"npb_{self.schema.messages[f.type_name].c_name}_msg"

    def desc_ref(self, f: Field) -> str:
        if self.is_map(f):
            return "&" + self.entry_desc(f)
        return f"{NPB}::MessageDescriptor<{self.q(f.type_name)}>::fields()"

    def descriptor_struct(self, name: str, entries: list[str], subs: list[str]) -> None:
        c = self.wc
        c(f"struct {name}")
        c("{")
        if entries:
            c(f"    static constexpr {RT}::FieldDesc fd[] = {{")
            for e in entries:
                c(f"        {e},")
            c("    };")
            c(
                f"    static constexpr auto fi = {RT}::pack_field_info<{RT}::field_info_words(fd)>(fd);"
            )
        else:
            c(f"    static constexpr {RT}::FieldInfo<1> fi{{}};")
        c(f"    static constexpr const pb_msgdesc_t* sub[] = {{{', '.join([*subs, 'nullptr'])}}};")
        c("};")

    @staticmethod
    def descriptor_init(prefix: str, fields: list[Field]) -> str:
        largest = max((f.number for f in fields), default=0)
        tag = str(largest) if largest <= 0xFFFF else f"static_cast<pb_size_t>({largest})"
        return (
            f"{{.field_info = {prefix}::fi.words, .submsg_info = {prefix}::sub, "
            f".default_value = nullptr, .field_callback = nullptr, .field_count = {len(fields)}, "
            f".required_field_count = 0, .largest_tag = {tag}}}"
        )

    def map_entry_descriptor(self, owner: str, f: Field) -> None:
        key, value = self.map_fields(f)
        mt = f"decltype({owner}::{ident(f.name)})"
        entries = []
        for x, helper in ((key, "map_key_field"), (value, "map_value_field")):
            entries.append(
                f"{RT}::{helper}<{mt}>(PB_ATYPE_STATIC | PB_HTYPE_SINGULAR | PB_LTYPE_MAP_{x.pbtype})"
            )
        subs = [self.desc_ref(value)] if value.kind is Kind.MESSAGE else []
        name = self.entry_desc(f)
        self.descriptor_struct(name[: -len("_msg")], entries, subs)
        c = self.wc
        c(
            f"constinit const pb_msgdesc_t {name} = "
            f"{self.descriptor_init(name[: -len('_msg')], [key, value])};"
        )

    def descriptor(self, msg: Message) -> None:
        cls = self.q(msg.full_name)
        fields = msg.fields_by_number()
        c = self.wc
        c("namespace")
        c("{")
        for f in fields:
            if f.kind is Kind.MESSAGE and self.is_map(f):
                self.map_entry_descriptor(cls, f)
        name = f"npb_{msg.c_name}"
        entries = [self.field_desc(f, cls) for f in fields]
        subs = [self.desc_ref(f) for f in fields if f.kind is Kind.MESSAGE]
        self.descriptor_struct(name, entries, subs)
        c("} // namespace")
        largest = max((f.number for f in msg.all_fields()), default=0)
        if largest > 0xFFFF:
            c(
                f'static_assert(sizeof(pb_size_t) >= 4, "{msg.full_name}: field number {largest} '
                f'needs PB_FIELD_32BIT");'
            )
        c(
            f"constinit const pb_msgdesc_t {cls.removeprefix('::')}::{DESC} = "
            f"{self.descriptor_init(name, fields)};"
        )
        c(f"static_assert(std::is_aggregate_v<{cls}>);")
        c(
            f"static_assert(std::is_standard_layout_v<{cls}> && std::is_trivially_copyable_v<{cls}>);"
        )
        for o in msg.oneofs():
            oc = f"{cls}::{oneof_class(o.name)}"
            c(
                f"static_assert(std::is_standard_layout_v<{oc}> && std::is_trivially_copyable_v<{oc}>);"
            )
        c()

    # --- files ----------------------------------------------------------------

    def includes(self) -> list[str]:
        excluded = set(EXCLUDED_IMPORTS) | set(self.exclude)
        return [output_stem(d) + ".pb.hpp" for d in self.file.dependencies if d not in excluded]

    def wh(self, line: str = "") -> None:
        self.h.append(line)

    def wc(self, line: str = "") -> None:
        self.cc.append(line)

    def _open_ns(self, detail: bool) -> None:
        if self.ns and detail:
            self.wh(f"namespace {self.ns}::{DETAIL}")
            self.wh("{")
        elif self.ns:
            self.wh(f"namespace {self.ns}")
            self.wh("{")
        elif detail:
            self.wh(f"namespace {DETAIL}")
            self.wh("{")
        if self.ns or detail:
            self.wh()

    def _close_ns(self, detail: bool) -> None:
        if self.h and self.h[-1]:
            self.wh()
        if self.ns and detail:
            self.wh(f"}} // namespace {self.ns}::{DETAIL}")
        elif self.ns:
            self.wh(f"}} // namespace {self.ns}")
        elif detail:
            self.wh(f"}} // namespace {DETAIL}")
        if self.ns or detail:
            self.wh()

    def types_nested(self) -> None:
        self._open_ns(False)
        for node in self._ordered:
            if node.enum is not None:
                self.enum(node.enum, ident(node.enum.local[-1]), "")
                self.wh()
            else:
                assert node.message is not None
                self.struct(node, ident(node.message.local[-1]), "")
        self._close_ns(False)

    def types_flat(self) -> None:
        nested_enums = [e for e in self.file.enums if len(e.local) > 1]
        top_enums = [e for e in self.file.enums if len(e.local) == 1]
        msgs = self.sorted_messages()
        by_name: dict[str, _Node] = {}

        def index(nodes: list[_Node]) -> None:
            for n in nodes:
                by_name[n.full_name] = n
                index(n.children)

        index(self.roots)
        self._open_ns(False)
        for e in top_enums:
            self.enum(e, ident(e.local[-1]), "")
            self.wh()
        for m in msgs:
            if len(m.local) == 1:
                self.wh(f"struct {ident(m.local[-1])};")
        self._close_ns(False)
        self._open_ns(True)
        for e in nested_enums:
            self.enum(e, self.names.flat(e.full_name), "")
            self.wh()
        for m in msgs:
            if len(m.local) > 1:
                self.wh(f"struct {self.names.flat(m.full_name)};")
        self._close_ns(True)
        for m in msgs:
            detail = len(m.local) > 1
            self._open_ns(detail)
            name = self.names.flat(m.full_name) if detail else ident(m.local[-1])
            self.struct(by_name[m.full_name], name, "")
            self._close_ns(detail)

    def generate(self) -> tuple[str, str]:
        f = self.file
        stem = output_stem(f.name)
        header = stem + ".pb.hpp"
        major, minor = (int(x) for x in __version__.split(".")[:2])
        banner = [
            f"// Generated by nanopb-mcpp {__version__} from {f.name}. Do not edit.",
            "// The licence of nanopb-mcpp does not extend to this generated file.",
        ]
        self.h += banner
        self.wh("#pragma once")
        self.wh()
        self.wh("#include <array>")
        self.wh("#include <cstddef>")
        self.wh("#include <cstdint>")
        self.wh("#include <memory>")
        self.wh()
        self.wh("#include <nanopb_mcpp/runtime.hpp>")
        self.wh("#include <pb.h>")
        incs = self.includes()
        if incs:
            self.wh()
        for inc in incs:
            self.wh(f'#include "{inc}"')
        self.wh()
        self.wh(f"static_assert({RT}::GeneratedCodeVersion<{major}, {minor}>::compatible,")
        self.wh(
            f'              "{f.name}: generated by nanopb-mcpp {__version__}, '
            'which this runtime does not support");'
        )
        self.wh()
        wide_oneof = [
            (m.full_name, x.number)
            for m in f.messages
            for o in m.oneofs()
            for x in o.fields
            if x.number > 0xFFFF
        ]
        if wide_oneof:
            name, number = wide_oneof[0]
            self.wh("#ifndef PB_FIELD_32BIT")
            self.wh(f'#error "{f.name}: the oneof member {name} {number} needs PB_FIELD_32BIT"')
            self.wh("#endif")
            self.wh()
        self.wh("NANOPB_MCPP_SUPPRESS_DEPRECATED_BEGIN")
        self.wh()
        if self.flat:
            self.types_flat()
        else:
            self.types_nested()
        for e in f.enums:
            self.enum_traits(e)
        msgs = self.sorted_messages()
        for m in msgs:
            self.traits(m)
        self.wh("NANOPB_MCPP_SUPPRESS_DEPRECATED_END")

        self.cc += banner
        self.wc(f'#include "{header}"')
        self.wc()
        self.wc("#include <cstddef>")
        self.wc("#include <type_traits>")
        self.wc()
        self.wc("#include <nanopb_mcpp/descriptor.hpp>")
        self.wc()
        wide = [
            m.full_name
            for m in f.messages
            for x in m.all_fields()
            if x.ctype in ("int64_t", "uint64_t")
        ]
        if wide:
            self.wc("#ifdef PB_WITHOUT_64BIT")
            self.wc(
                f'#error "{f.name} has 64-bit integer fields ({wide[0]}), which PB_WITHOUT_64BIT excludes"'
            )
            self.wc("#endif")
            self.wc()
        # nanopb's fixed64 coding (double) needs 64-bit types: without them
        # it fails at run time ("invalid data_size"), and pb.h drops
        # PB_CONVERT_DOUBLE_FLOAT. A double of 4 bytes (AVR) needs the
        # conversion, else decoding writes 8 bytes into it.
        doubles = [m.full_name for m in f.messages for x in m.all_fields() if x.ctype == "double"]
        if doubles:
            self.wc("#ifdef PB_WITHOUT_64BIT")
            self.wc(
                f'#error "{f.name} has double fields ({doubles[0]}), which PB_WITHOUT_64BIT excludes"'
            )
            self.wc("#elif !defined(PB_CONVERT_DOUBLE_FLOAT)")
            self.wc(
                f'static_assert(sizeof(double) == 8, "{f.name} has double fields ({doubles[0]}), '
                'which need PB_CONVERT_DOUBLE_FLOAT where double is not 8 bytes");'
            )
            self.wc("#endif")
            self.wc()
        self.wc("NANOPB_MCPP_SUPPRESS_DEPRECATED_BEGIN")
        self.wc()
        sizes = sorted(
            {
                x.max_size
                for m in f.messages
                for x in m.all_fields()
                if x.kind is Kind.BYTES and x.max_size is not None
            }
        )
        for n in sizes:
            self.wc(
                f"static_assert({RT}::bytes_layout_ok<{NPB}::inplace_bytes<{n}>>(), "
                '"inplace_bytes differs from PB_BYTES_ARRAY_T");'
            )
        if sizes:
            self.wc()
        for m in msgs:
            self.descriptor(m)
        self.wc("NANOPB_MCPP_SUPPRESS_DEPRECATED_END")
        return "\n".join(self.h) + "\n", "\n".join(self.cc) + "\n"
