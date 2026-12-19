"""Direction-aware schema comparison."""

from __future__ import annotations

import hashlib
import json
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any

from contract_diff.refs import deref

MAX_DEPTH = 12
UPPER = ("maximum", "maxLength", "maxItems")
LOWER = ("minimum", "minLength", "minItems")
Emit = Callable[[str, str, str], None]


@dataclass
class View:
    """A resolved, allOf-merged one-level view of a schema."""

    ref: str | None = None
    types: tuple[str, ...] = ()
    nullable: bool = False
    props: dict[str, Any] = field(default_factory=dict)
    required: set[str] = field(default_factory=set)
    items: Any = None
    enum: list[Any] | None = None
    ranges: dict[str, float] = field(default_factory=dict)
    variants: list[Any] = field(default_factory=list)


def _flatten(raw: Any, root: dict[str, Any], depth: int) -> tuple[list[dict[str, Any]], str | None]:
    node, ref = deref(raw, root)
    if not isinstance(node, dict):
        return [], ref
    parts = [node]
    if depth < MAX_DEPTH and isinstance(node.get("allOf"), list):
        for member in node["allOf"]:
            parts.extend(_flatten(member, root, depth + 1)[0])
    return parts, ref


def view(raw: Any, root: dict[str, Any]) -> View:
    """Resolve refs and merge allOf into a normalized view."""
    parts, ref = _flatten(raw, root, 0)
    v = View(ref=ref)
    seen_type = seen_null = False
    for part in parts:
        if "type" in part and not seen_type:
            seen_type = True
            t = part["type"]
            names = [t] if isinstance(t, str) else [x for x in t if isinstance(x, str)] if isinstance(t, list) else []
            v.types = tuple(sorted(x for x in names if x != "null"))
            v.nullable = "null" in names
        if "nullable" in part and not seen_null:
            seen_null = True
            v.nullable = v.nullable or part["nullable"] is True
        if isinstance(part.get("properties"), dict):
            v.props.update(part["properties"])
        if isinstance(part.get("required"), list):
            v.required |= {x for x in part["required"] if isinstance(x, str)}
        if v.items is None and "items" in part:
            v.items = part["items"]
        if v.enum is None and isinstance(part.get("enum"), list):
            v.enum = part["enum"]
        for kw in UPPER + LOWER:
            val = part.get(kw)
            if kw not in v.ranges and isinstance(val, (int, float)) and not isinstance(val, bool):
                v.ranges[kw] = val
        if not v.variants:
            for kw in ("oneOf", "anyOf"):
                if isinstance(part.get(kw), list):
                    v.variants.extend(part[kw])
    return v


def _canon(value: Any) -> str:
    return json.dumps(value, sort_keys=True, separators=(",", ":"))


def variant_key(raw: Any) -> str:
    """Return the ref name of a direct component ref, else a content hash."""
    ref = raw.get("$ref") if isinstance(raw, dict) else None
    if isinstance(ref, str) and ref.startswith("#/components/schemas/"):
        return ref.rsplit("/", 1)[1]
    return hashlib.sha256(_canon(raw).encode("utf-8")).hexdigest()[:8]


class SchemaDiffer:
    """Compare two schemas, emitting side-independent kinds mapped to rules."""

    def __init__(self, root_old: dict[str, Any], root_new: dict[str, Any], side: str, emit: Emit):
        self.ro, self.rn, self.side, self.emit = root_old, root_new, side, emit
        self.prefix = "REQ_" if side == "request" else "RESP_"
        self.warnings = 0

    def _e(self, kind: str, loc: str, key: str = "") -> None:
        self.emit(self.prefix + kind, loc, key)

    def compare(
        self, old: Any, new: Any, loc: str, stack: tuple[tuple[str, str], ...] = (), depth: int = 0
    ) -> None:
        """Compare two schemas located at ``loc``."""
        if depth > MAX_DEPTH:
            self.warnings += 1
            return
        ov, nv = view(old, self.ro), view(new, self.rn)
        if ov.ref is not None and nv.ref is not None:
            pair = (ov.ref, nv.ref)
            if pair in stack:
                return
            stack = stack + (pair,)
        if ov.types and nv.types and ov.types != nv.types:
            kind = "TYPE_CHANGED"
            if self.side == "request" and ov.types == ("integer",) and nv.types == ("number",):
                kind = "TYPE_WIDENED"
            elif self.side == "response" and ov.types == ("number",) and nv.types == ("integer",):
                kind = "TYPE_NARROWED"
            self._e(kind, loc, f"{'|'.join(ov.types)}->{'|'.join(nv.types)}")
            return
        if nv.nullable and not ov.nullable:
            self._e("NULLABLE_ADDED", loc)
        elif ov.nullable and not nv.nullable:
            self._e("NULLABLE_REMOVED", loc)
        self._enum(ov, nv, loc)
        self._ranges(ov, nv, loc)
        self._props(ov, nv, loc, stack, depth)
        if ov.items is not None and nv.items is not None:
            self.compare(ov.items, nv.items, loc + "[]", stack, depth + 1)
        self._variants(ov, nv, loc)

    def _enum(self, ov: View, nv: View, loc: str) -> None:
        if ov.enum is None and nv.enum is None:
            return
        if ov.enum is None:
            self._e("ENUM_CONSTRAINT_ADDED", loc)
        elif nv.enum is None:
            self._e("ENUM_CONSTRAINT_REMOVED", loc)
        else:
            old = {_canon(x): x for x in ov.enum}
            new = {_canon(x): x for x in nv.enum}
            for c in new.keys() - old.keys():
                self._e("ENUM_VALUE_ADDED", loc, _enum_key(new[c]))
            for c in old.keys() - new.keys():
                self._e("ENUM_VALUE_REMOVED", loc, _enum_key(old[c]))

    def _ranges(self, ov: View, nv: View, loc: str) -> None:
        for kw in UPPER + LOWER:
            o, n = ov.ranges.get(kw), nv.ranges.get(kw)
            if o == n:
                continue
            if o is None:
                tight = True
            elif n is None:
                tight = False
            else:
                tight = n < o if kw in UPPER else n > o
            self._e("RANGE_TIGHTENED" if tight else "RANGE_LOOSENED", loc, kw)

    def _props(self, ov: View, nv: View, loc: str, stack: tuple[tuple[str, str], ...], depth: int) -> None:
        for name in ov.props.keys() | nv.props.keys():
            ploc = f"{loc}.{name}"
            if name not in ov.props:
                kind = "PROP_ADDED_REQUIRED" if name in nv.required else "PROP_ADDED_OPTIONAL"
                self._e(kind, ploc, name)
            elif name not in nv.props:
                self._e("PROP_REMOVED", ploc, name)
            else:
                if name in nv.required and name not in ov.required:
                    self._e("PROP_BECAME_REQUIRED", ploc, name)
                elif name in ov.required and name not in nv.required:
                    self._e("PROP_BECAME_OPTIONAL", ploc, name)
                self.compare(ov.props[name], nv.props[name], ploc, stack, depth + 1)

    def _variants(self, ov: View, nv: View, loc: str) -> None:
        old = {variant_key(x) for x in ov.variants}
        new = {variant_key(x) for x in nv.variants}
        for k in new - old:
            self._e("VARIANT_ADDED", loc, k)
        for k in old - new:
            self._e("VARIANT_REMOVED", loc, k)


def _enum_key(value: Any) -> str:
    return value if isinstance(value, str) else _canon(value)
