# SPDX-License-Identifier: Zlib
"""Find the problems that stop the generator, with their location.

The rule checker reports the same problems as findings (`BOUNDED`,
`OPTIONS_UNSUPPORTED`, `ENUM_INTSIZE_FITS`, `C_NAME_UNIQUE`), so both use
the functions here.
"""

from __future__ import annotations

from collections.abc import Callable, Iterator
from dataclasses import dataclass

from .errors import UserError
from .model import (
    EffectiveOptions,
    EnumType,
    Field,
    File,
    Kind,
    Location,
    Message,
    Oneof,
    Rules,
    Schema,
)
from .naming import (
    DETAIL,
    MESSAGE_RESERVED,
    ONEOF_RESERVED,
    CppNames,
    enum_value_names,
    ident,
    oneof_class,
)

#: Options nanopb-mcpp cannot honour, with the reason.
REJECTED_OPTIONS = {
    "packed_struct": "packed structures cannot hold the C++ storage types",
    "no_unions": "a oneof is always stored as a union",
    "anonymous_oneof": "a oneof is always stored as a named union",
    "submsg_callback": "fields with callbacks are not supported",
    "callback_datatype": "fields with callbacks are not supported",
    "callback_function": "fields with callbacks are not supported",
    "proto3_singular_msgs": "submessages keep their presence, stored as nanopb::optional",
    "default_has": "fields start without a value",
    "label_override": "proto3 has no required fields",
    "initializer": "messages are zero-initialized",
}

#: Values of the option `type` that are rejected.
REJECTED_TYPES = {
    "FT_POINTER": "fields allocated on the heap are not supported",
    "FT_CALLBACK": "fields with callbacks are not supported",
}


@dataclass(frozen=True)
class Problem:
    """Describe a problem of the schema: the check that found it and where."""

    rule: str
    message: str
    location: Location
    element: str

    def error(self) -> UserError:
        return UserError(self.message, self.location)


def rejected_options(
    opts: EffectiveOptions,
    element: str,
    location: Location,
    inherited: EffectiveOptions | None = None,
) -> Iterator[Problem]:
    """Report the rejected options of an element that its parent does not already set."""
    parent = inherited.explicit if inherited is not None else {}
    for name, value in opts.explicit.items():
        if parent.get(name) == value:
            continue  # reported at the parent
        if name in REJECTED_OPTIONS:
            yield Problem(
                "OPTIONS_UNSUPPORTED",
                f"{element}: option {name}:{value} is not supported: {REJECTED_OPTIONS[name]}",
                location,
                element,
            )
        elif name == "type" and value in REJECTED_TYPES:
            yield Problem(
                "OPTIONS_UNSUPPORTED",
                f"{element}: option type:{value} is not supported: {REJECTED_TYPES[value]}",
                location,
                element,
            )


def bound_hint(f: Field) -> str:
    opts = []
    if f.kind is Kind.STRING and f.options.max_length is None and f.options.max_size is None:
        opts.append("max_length")
    if f.kind is Kind.BYTES and f.options.max_size is None:
        opts.append("max_size")
    if f.rules is Rules.REPEATED and f.options.max_count is None:
        opts.append("max_count")
    return " and ".join(opts)


def unbounded(f: Field, schema: Schema) -> Problem | None:
    """Return the problem of a field that nanopb cannot store statically."""
    if f.allocation == "STATIC" or "type" in f.options.explicit:
        return None
    name = f"{f.message}.{f.name}"
    hint = bound_hint(f)
    if hint:
        example = " ".join(f"{o}:16" if o != "max_count" else f"{o}:8" for o in hint.split(" and "))
        sub = schema.messages.get(f.type_name) if f.kind is Kind.MESSAGE else None
        what = "map" if sub is not None and sub.map_entry else f.proto_type
        return Problem(
            "BOUNDED",
            f"field {name} ({'repeated ' if f.rules is Rules.REPEATED else ''}{what}) has no "
            f"bound: set {hint} in the .options file, for example '{name} {example}'",
            f.location,
            name,
        )
    return Problem(
        "BOUNDED",
        f"field {name} cannot be stored statically: its message type {f.type_name} "
        "contains itself, or a field of it has no bound",
        f.location,
        name,
    )


def recursive_messages(schema: Schema) -> set[str]:
    """Return the messages that contain themselves through message fields.

    nanopb stores such messages with callbacks (it sets their option `type`
    to `FT_CALLBACK` itself), which the C++ output cannot do.
    """
    graph = {m.full_name: set(m.dependencies()) for m in schema.messages.values()}
    out: set[str] = set()
    for start, deps in graph.items():
        stack = list(deps)
        seen: set[str] = set()
        while stack:
            n = stack.pop()
            if n == start:
                out.add(start)
                break
            if n in seen or n not in graph:
                continue
            seen.add(n)
            stack.extend(graph[n])
    return out


def enum_base(e: EnumType, enum_size: str) -> tuple[int, bool]:
    """Return the width in bits and the signedness of an enum's C++ base."""
    if enum_size == "int":
        return 32, True
    lo, hi = e.min_value, e.max_value
    signed = lo < 0
    bits = e.options.enum_intsize
    if not bits:
        bits = next(b for b in (8, 16, 32, 64) if fits(lo, hi, b, signed))
    return bits, signed


def fits(lo: int, hi: int, bits: int, signed: bool) -> bool:
    """Return whether every value of `lo`..`hi` fits an integer of `bits` bits."""
    if signed:
        return -(1 << (bits - 1)) <= lo and hi < (1 << (bits - 1))
    return lo >= 0 and hi < (1 << bits)


def enum_intsize_problem(e: EnumType) -> Problem | None:
    bits = e.options.enum_intsize
    if not bits:
        return None
    signed = e.has_negative
    if fits(e.min_value, e.max_value, bits, signed):
        return None
    return Problem(
        "ENUM_INTSIZE_FITS",
        f"enum {e.full_name}: values {e.min_value}..{e.max_value} do not fit "
        f"enum_intsize:IS_{bits}",
        e.location,
        e.full_name,
    )


def name_conflicts(msg: Message, names: CppNames) -> Iterator[Problem]:
    """Find names that two elements would both declare in the struct of `msg`.

    The struct holds a member per field and oneof, the nested messages,
    enums and oneof classes, and the names in `MESSAGE_RESERVED`. A oneof
    class holds the names in `ONEOF_RESERVED`, and per member an accessor and
    `emplace_<member>()`; its `Case` has the enumerator `none`. C++ also
    forbids a member of a class, other than a data member, to have the name
    of that class, and a data member of that name hides the class from the
    members declared after it, so none of these names may be the struct's own.
    """
    seen: dict[str, str] = dict.fromkeys(MESSAGE_RESERVED, "the generated constant")

    def claim(
        scope: dict[str, str], name: str, owner: str, loc: Location, where: str
    ) -> Iterator[Problem]:
        other = scope.get(name)
        if other is not None:
            yield Problem(
                "CPP_NAME_CONFLICT",
                f"{where}: {owner} and {other} both need the C++ name '{name}'; rename one of them",
                loc,
                f"{msg.full_name}.{owner.split()[1]}",
            )
        else:
            scope[name] = owner

    where = f"message {msg.full_name}"
    own = ident(msg.local[-1])

    def same_as_own(what: str, loc: Location, element: str) -> Problem:
        return Problem(
            "CPP_NAME_CONFLICT",
            f"{where}: {what} has the name of the message that contains it, which C++ does "
            "not allow; rename one of them",
            loc,
            element,
        )

    if own in MESSAGE_RESERVED:
        yield Problem(
            "CPP_NAME_CONFLICT",
            f"{where}: the message needs the C++ name '{own}', which its struct declares as "
            "a member; rename the message",
            msg.location,
            msg.full_name,
        )
    for other in names.schema.messages.values():
        if other.package == msg.package and other.local[:-1] == msg.local and not other.map_entry:
            owner = f"message {other.local[-1]}"
            if ident(other.local[-1]) == own:
                yield same_as_own(f"nested {owner}", other.location, other.full_name)
            yield from claim(seen, ident(other.local[-1]), owner, other.location, where)
    for e in names.schema.enums.values():
        if e.package == msg.package and e.local[:-1] == msg.local:
            owner = f"enum {e.local[-1]}"
            if ident(e.local[-1]) == own:
                yield same_as_own(f"nested {owner}", e.location, e.full_name)
            yield from claim(seen, ident(e.local[-1]), owner, e.location, where)
    for member in msg.members:
        element = f"{msg.full_name}.{member.name}"
        if isinstance(member, Oneof):
            if ident(member.name) == own:
                yield same_as_own(f"oneof {member.name}", member.location, element)
            if oneof_class(member.name) == own:
                yield same_as_own(
                    f"the class {own} of oneof {member.name}", member.location, element
                )
            yield from claim(
                seen, ident(member.name), f"oneof {member.name}", member.location, where
            )
            yield from claim(
                seen,
                oneof_class(member.name),
                f"oneof {member.name} (its class)",
                member.location,
                where,
            )
            yield from oneof_conflicts(msg, member, claim)
        else:
            if ident(member.name) == own:
                yield same_as_own(f"field {member.name}", member.location, element)
            yield from claim(
                seen, ident(member.name), f"field {member.name}", member.location, where
            )


def oneof_conflicts(
    msg: Message, oneof: Oneof, claim: Callable[..., Iterator[Problem]]
) -> Iterator[Problem]:
    """Find names that two elements would both declare in the class of a oneof."""
    where = f"oneof {msg.full_name}.{oneof.name}"
    cls = oneof_class(oneof.name)
    if cls in ONEOF_RESERVED:
        yield Problem(
            "CPP_NAME_CONFLICT",
            f"{where}: the class of the oneof needs the C++ name '{cls}', which the class "
            "declares as a member; rename the oneof",
            oneof.location,
            f"{msg.full_name}.{oneof.name}",
        )
    scope: dict[str, str] = dict.fromkeys(ONEOF_RESERVED, "the generated member")
    cases: dict[str, str] = {"none": "the case of no member"}
    for f in oneof.fields:
        owner = f"field {f.name}"
        if ident(f.name) == cls:
            yield Problem(
                "CPP_NAME_CONFLICT",
                f"{where}: field {f.name} has the name {cls} of the class of the oneof, which "
                "C++ does not allow; rename one of them",
                f.location,
                f"{msg.full_name}.{f.name}",
            )
        yield from claim(scope, ident(f.name), owner, f.location, where)
        yield from claim(scope, "emplace_" + f.name, owner, f.location, where)
        yield from claim(cases, ident(f.name), owner, f.location, where + " (enum Case)")


def enum_conflicts(e: EnumType) -> Iterator[Problem]:
    """Find values of `e` whose C++ names are equal after keywords and macros are renamed."""
    seen: dict[str, str] = {}
    for v, name in zip(e.values, enum_value_names(e), strict=True):
        other = seen.get(name)
        if other is not None:
            yield Problem(
                "CPP_NAME_CONFLICT",
                f"enum {e.full_name}: values {v.name} and {other} both need the C++ name "
                f"'{name}'; rename one of them",
                v.location,
                f"{e.full_name}.{v.name}",
            )
        seen.setdefault(name, v.name)


def _clashes(
    claims: list[tuple[str, EnumType | Message]], file: File
) -> Iterator[tuple[EnumType | Message, str, str]]:
    """Find the types of `file` that claim a name an other type claimed first.

    `claims` pairs each name with the type that needs it, in declaration
    order. A type of `file` clashes with an earlier type of `file`, or with
    any type of another file. Yield the type, the name and the other type.
    """
    by_name: dict[str, list[EnumType | Message]] = {}
    for name, t in claims:
        by_name.setdefault(name, []).append(t)
    for name, types in by_name.items():
        for i, t in enumerate(types):
            if t.file != file.name:
                continue
            for j, o in enumerate(types):
                if o.full_name != t.full_name and (o.file != file.name or j < i):
                    yield t, name, o.full_name
                    break


def type_name_conflicts(schema: Schema, file: File, names: CppNames) -> Iterator[Problem]:
    """Find types of `file` whose generated names clash with those of other types.

    Check the names that share a scope: the qualified C++ name of every type
    of the package; the flat name `Outer_Inner` of the nested types of the
    package, which their files define in the namespace `nanopb_mcpp_detail`
    of the package when they cannot be nested; and the C name of the
    messages of the file, which names their descriptors in the anonymous
    namespace of the `.pb.cpp` (`npb_<c_name>`, and `npb_<c_name>_msg` for
    a map entry).
    """
    map_locations = _map_field_locations(file, schema)
    package = [f for f in schema.files.values() if f.package == file.package]
    types: list[EnumType | Message] = []
    for f in package:
        types.extend(f.enums)
        types.extend(f.messages)
    ns = "::" + CppNames.namespace(file.package_parts) if file.package else ""
    detail = f"{ns}::{DETAIL}::"
    descriptors: list[tuple[str, EnumType | Message]] = []
    for m in file.messages:
        descriptors.append((f"npb_{m.c_name}", m))
        if m.map_entry:
            descriptors.append((f"npb_{m.c_name}_msg", m))
    found = [
        *(
            (t, f"the C++ name {q}", o)
            for t, q, o in _clashes([(names.qualified(t.full_name), t) for t in types], file)
        ),
        *(
            (t, f"the flat C++ name {detail}{n}", o)
            for t, n, o in _clashes(
                [(names.flat(t.full_name), t) for t in types if len(t.local) > 1], file
            )
        ),
        *(
            (
                t,
                f"the C name {t.c_name}"
                if t.c_name == schema.messages[o].c_name
                else f"the descriptor name {d} of the generated source",
                o,
            )
            for t, d, o in _clashes(descriptors, file)
        ),
    ]
    reported: set[str] = set()
    for t, what, other in found:
        if t.full_name in reported:
            continue
        reported.add(t.full_name)
        location = t.location
        if not location.line and t.full_name in map_locations:
            location = map_locations[t.full_name]
        yield Problem(
            "C_NAME_UNIQUE",
            f"{t.full_name} and {other} both map to {what}",
            location,
            t.full_name,
        )


def _map_field_locations(file: File, schema: Schema) -> dict[str, Location]:
    """Return the location of the map field that uses each map entry type."""
    out: dict[str, Location] = {}
    for msg in file.messages:
        for f in msg.all_fields():
            sub = schema.messages.get(f.type_name) if f.kind is Kind.MESSAGE else None
            if sub is not None and sub.map_entry:
                out[sub.full_name] = f.location
    return out


def problems(schema: Schema, file: File, enum_size: str) -> list[Problem]:
    """Return every problem that stops the generator for `file`."""
    out: list[Problem] = []
    names = CppNames(schema)
    map_locations = _map_field_locations(file, schema)
    recursive = recursive_messages(schema)
    out += rejected_options(file.options, file.name, file.location)
    parents = {m.full_name: m.options for m in file.messages}
    for e in file.enums:
        parent = parents.get(e.full_name.rsplit(".", 1)[0], file.options)
        out += rejected_options(e.options, f"enum {e.full_name}", e.location, parent)
        if enum_size == "nanopb":
            p = enum_intsize_problem(e)
            if p:
                out.append(p)
        out += enum_conflicts(e)
    for msg in file.messages:
        parent = parents.get(msg.full_name.rsplit(".", 1)[0], file.options)
        out += rejected_options(msg.options, f"message {msg.full_name}", msg.location, parent)
        for oname, (oopts, oloc) in msg.oneof_options.items():
            out += rejected_options(oopts, f"oneof {msg.full_name}.{oname}", oloc, msg.options)
        if msg.full_name in recursive:
            for f in msg.all_fields():
                if f.kind is Kind.MESSAGE and f.type_name in recursive:
                    out.append(
                        Problem(
                            "BOUNDED",
                            f"field {msg.full_name}.{f.name} cannot be stored statically: its "
                            f"message type {f.type_name} contains itself",
                            f.location,
                            f"{msg.full_name}.{f.name}",
                        )
                    )
            continue
        for f in msg.all_fields():
            fparent = msg.options
            if f.oneof is not None and f.oneof in msg.oneof_options:
                fparent = msg.oneof_options[f.oneof][0]
            out += rejected_options(
                f.options, f"field {msg.full_name}.{f.name}", f.location, fparent
            )
            p = unbounded(f, schema)
            if p:
                if msg.map_entry and not p.location.line and msg.full_name in map_locations:
                    p = Problem(p.rule, p.message, map_locations[msg.full_name], p.element)
                out.append(p)
            sub = schema.messages.get(f.type_name) if f.kind is Kind.MESSAGE else None
            if sub is not None and sub.map_entry and f.rules is Rules.FIXARRAY:
                out.append(
                    Problem(
                        "OPTIONS_UNSUPPORTED",
                        f"field {msg.full_name}.{f.name}: option fixed_count is not "
                        "supported on a map",
                        f.location,
                        f"{msg.full_name}.{f.name}",
                    )
                )
        if not msg.map_entry:
            out += name_conflicts(msg, names)
    out += type_name_conflicts(schema, file, names)
    unique: dict[tuple[str, str], Problem] = {}
    for p in out:
        unique.setdefault((p.message, str(p.location)), p)
    return list(unique.values())
