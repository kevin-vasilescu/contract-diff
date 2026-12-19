"""Local JSON-pointer $ref resolution."""

from __future__ import annotations

from typing import Any
from urllib.parse import unquote

from contract_diff.models import SpecError

MAX_CHAIN = 20


def resolve_pointer(root: dict[str, Any], ref: str) -> Any:
    """Resolve a local ``#/...`` reference against the document root."""
    if not ref.startswith("#"):
        raise SpecError(f"external $ref '{ref}' is not supported: bundle the spec first")
    if ref == "#":
        return root
    if not ref.startswith("#/"):
        raise SpecError(f"invalid $ref '{ref}'")
    cur: Any = root
    for part in ref[2:].split("/"):
        part = unquote(part).replace("~1", "/").replace("~0", "~")
        if isinstance(cur, dict) and part in cur:
            cur = cur[part]
        elif isinstance(cur, list) and part.isdigit() and int(part) < len(cur):
            cur = cur[int(part)]
        else:
            raise SpecError(f"$ref '{ref}' does not resolve")
    return cur


def deref(node: Any, root: dict[str, Any]) -> tuple[Any, str | None]:
    """Follow a ref chain; return the target and the last ref followed."""
    last: str | None = None
    seen: set[str] = set()
    while isinstance(node, dict) and isinstance(node.get("$ref"), str):
        last = node["$ref"]
        if last in seen or len(seen) >= MAX_CHAIN:
            raise SpecError(f"$ref chain too long or cyclic at '{last}'")
        seen.add(last)
        node = resolve_pointer(root, last)
    return node, last


def check_all_refs(root: dict[str, Any]) -> None:
    """Verify every $ref in the document is local and resolvable."""
    stack: list[Any] = [root]
    while stack:
        cur = stack.pop()
        if isinstance(cur, dict):
            ref = cur.get("$ref")
            if isinstance(ref, str):
                resolve_pointer(root, ref)
            stack.extend(cur.values())
        elif isinstance(cur, list):
            stack.extend(cur)
