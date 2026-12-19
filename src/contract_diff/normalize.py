"""Normalized operation model built from a loaded spec."""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any

from contract_diff.models import SpecError
from contract_diff.refs import check_all_refs, deref

METHODS = ("get", "put", "post", "delete", "patch", "options", "head", "trace")
_PARAM = re.compile(r"\{([^}]*)\}")


def normalize_path(path: str) -> str:
    """Replace every ``{...}`` segment with ``{}``."""
    return _PARAM.sub("{}", path)


def media_type(name: str) -> str:
    """Lower-case a media type and strip its parameters."""
    return name.split(";", 1)[0].strip().lower()


@dataclass
class Param:
    """A normalized parameter."""

    location: str
    name: str
    required: bool
    schema: Any


@dataclass
class Body:
    """A normalized request body."""

    required: bool
    media: dict[str, Any]


@dataclass
class Operation:
    """A normalized operation."""

    method: str
    npath: str
    path: str
    operation_id: str | None
    deprecated: bool
    params: dict[tuple[str, Any], Param]
    body: Body | None
    responses: dict[str, dict[str, Any]]
    alternatives: frozenset[frozenset[str]]
    is_open: bool

    @property
    def label(self) -> str:
        """Return ``METHOD path`` using this operation's own template."""
        return f"{self.method} {self.path}"


@dataclass
class Model:
    """A normalized spec."""

    root: dict[str, Any]
    title: str
    version: Any
    ops: dict[tuple[str, str], Operation] = field(default_factory=dict)


def _dict(node: Any) -> dict[str, Any]:
    return node if isinstance(node, dict) else {}


def _media_map(content: Any, root: dict[str, Any]) -> dict[str, Any]:
    out: dict[str, Any] = {}
    for name in sorted(_dict(content)):
        mt = media_type(name)
        if mt not in out:
            out[mt] = _dict(content[name]).get("schema", {})
    return out


def _params(
    raw: Any, root: dict[str, Any], template: str, into: dict[tuple[str, Any], Param]
) -> None:
    names = _PARAM.findall(template)
    for item in raw if isinstance(raw, list) else []:
        p, _ = deref(item, root)
        if not isinstance(p, dict) or not isinstance(p.get("name"), str):
            continue
        where, name = p.get("in"), p["name"]
        if where not in ("path", "query", "header", "cookie"):
            continue
        schema = p.get("schema")
        if schema is None:
            media = _media_map(p.get("content"), root)
            schema = media[sorted(media)[0]] if media else {}
        if where == "path":
            pos = names.index(name) + 1 if name in names else 0
            key: tuple[str, Any] = ("path", pos or name)
            loc = f"parameter path position {pos}" if pos else f"parameter path {name}"
            required = True
        else:
            shown = name.lower() if where == "header" else name
            key = (where, shown)
            loc = f"parameter {where} {shown}"
            required = p.get("required") is True
        into[key] = Param(loc, name, required, schema)


def _alternatives(op: dict[str, Any], root: dict[str, Any]) -> frozenset[frozenset[str]]:
    sec = op["security"] if "security" in op else root.get("security")
    if not isinstance(sec, list):
        return frozenset()
    return frozenset(frozenset(r) for r in sec if isinstance(r, dict))


def build_model(root: dict[str, Any]) -> Model:
    """Normalize a loaded spec into operations keyed by (METHOD, normalized path)."""
    check_all_refs(root)
    info = _dict(root.get("info"))
    model = Model(root, str(info.get("title", "")), info.get("version"))
    templates: dict[str, str] = {}
    for template, item in sorted(_dict(root.get("paths")).items()):
        if not isinstance(item, dict):
            continue
        npath = normalize_path(template)
        if templates.setdefault(npath, template) != template:
            raise SpecError(f"ambiguous paths: '{templates[npath]}' and '{template}'")
        for method in METHODS:
            op = item.get(method)
            if not isinstance(op, dict):
                continue
            params: dict[tuple[str, Any], Param] = {}
            _params(item.get("parameters"), root, template, params)
            _params(op.get("parameters"), root, template, params)
            body = None
            rb, _ = deref(op.get("requestBody"), root)
            if isinstance(rb, dict):
                body = Body(rb.get("required") is True, _media_map(rb.get("content"), root))
            responses: dict[str, dict[str, Any]] = {}
            for status, resp in _dict(op.get("responses")).items():
                r, _ = deref(resp, root)
                responses[str(status)] = _media_map(_dict(r).get("content"), root)
            alts = _alternatives(op, root)
            op_id = op.get("operationId")
            model.ops[(method.upper(), npath)] = Operation(
                method.upper(),
                npath,
                template,
                op_id if isinstance(op_id, str) else None,
                op.get("deprecated") is True,
                params,
                body,
                responses,
                alts,
                not alts or frozenset() in alts,
            )
    return model
