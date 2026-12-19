"""Safe loading of JSON and YAML specs."""

from __future__ import annotations

import datetime as dt
import json
from pathlib import Path
from typing import Any

import yaml

from contract_diff.models import SpecError

MAX_BYTES = 5 * 1024 * 1024
MAX_NODES = 2_000_000
_BOMB = "spec too large or contains an alias expansion bomb"


def _expanded_size(node: yaml.Node, memo: dict[int, int]) -> int:
    """Return the size of a YAML node graph after alias expansion."""
    key = id(node)
    if key in memo:
        return memo[key]
    total = 1
    if isinstance(node, yaml.MappingNode):
        for k, v in node.value:
            total += _expanded_size(k, memo) + _expanded_size(v, memo)
            if total > MAX_NODES:
                break
    elif isinstance(node, yaml.SequenceNode):
        for item in node.value:
            total += _expanded_size(item, memo)
            if total > MAX_NODES:
                break
    memo[key] = total
    return total


def _convert(value: Any, counter: list[int]) -> Any:
    """Convert YAML artifacts to JSON-like data, counting visited nodes."""
    counter[0] += 1
    if counter[0] > MAX_NODES:
        raise SpecError(_BOMB)
    if isinstance(value, dict):
        return {str(k): _convert(v, counter) for k, v in value.items()}
    if isinstance(value, (list, tuple, set)):
        return [_convert(v, counter) for v in value]
    if isinstance(value, (dt.datetime, dt.date)):
        return value.isoformat()
    return value


def parse_text(text: str) -> dict[str, Any]:
    """Parse spec text (JSON when it starts with a brace, else YAML)."""
    text = text.replace("\r\n", "\n").lstrip("\ufeff")
    try:
        if text.lstrip().startswith("{"):
            data = json.loads(text)
        else:
            node = yaml.compose(text, Loader=yaml.SafeLoader)
            if node is not None and _expanded_size(node, {}) > MAX_NODES:
                raise SpecError(_BOMB)
            data = yaml.safe_load(text)
        data = _convert(data, [0])
    except SpecError:
        raise
    except (ValueError, yaml.YAMLError) as exc:
        raise SpecError(f"cannot parse spec: {str(exc).splitlines()[0] if str(exc) else 'invalid syntax'}") from exc
    except RecursionError as exc:
        raise SpecError("spec is nested too deeply") from exc
    return check_root(data)


def check_root(data: Any) -> dict[str, Any]:
    """Validate the document root and return it."""
    if not isinstance(data, dict):
        raise SpecError("the spec root must be an object")
    if str(data.get("swagger", "")).startswith("2"):
        raise SpecError("Swagger 2.0 is not supported: convert it to OpenAPI 3 first")
    version = data.get("openapi")
    if not isinstance(version, str) or not version.startswith(("3.0.", "3.1.")):
        raise SpecError("the 'openapi' field must start with 3.0. or 3.1.")
    return data


def load_spec(path: str | Path) -> dict[str, Any]:
    """Load a spec file, enforcing the size cap."""
    p = Path(path)
    try:
        raw = p.read_bytes()
    except OSError as exc:
        raise SpecError(f"cannot read {p.name}: {exc.strerror}") from exc
    if len(raw) > MAX_BYTES:
        raise SpecError(f"{p.name} is larger than 5 MB")
    try:
        text = raw.decode("utf-8-sig")
    except UnicodeDecodeError as exc:
        raise SpecError(f"{p.name} is not valid UTF-8") from exc
    try:
        return parse_text(text)
    except SpecError as exc:
        raise SpecError(f"{p.name}: {exc}") from exc
