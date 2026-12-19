"""Required-versus-actual version bump check."""

from __future__ import annotations

import re

_VERSION = re.compile(r"^v?(\d+)\.(\d+)\.(\d+)(-[0-9A-Za-z.-]+)?(\+[0-9A-Za-z.-]+)?$")
_RANK = {"none": 0, "patch": 1, "minor": 2, "major": 3}


def parse_version(text: object) -> tuple[int, int, int] | None:
    """Parse a semantic version into a numeric triple, or None."""
    if not isinstance(text, str):
        return None
    m = _VERSION.match(text.strip())
    if not m:
        return None
    return int(m.group(1)), int(m.group(2)), int(m.group(3))


def actual_bump(old: object, new: object) -> str:
    """Return major, minor, patch, none, downgrade or unparseable."""
    a, b = parse_version(old), parse_version(new)
    if a is None or b is None:
        return "unparseable"
    if a == b:
        return "none"
    if b < a:
        return "downgrade"
    if b[0] > a[0]:
        return "major"
    if b[1] > a[1]:
        return "minor"
    return "patch"


def status(required: str, actual: str) -> str:
    """Return OK, INSUFFICIENT, DOWNGRADE or UNPARSEABLE."""
    if actual == "unparseable":
        return "UNPARSEABLE"
    if actual == "downgrade":
        return "DOWNGRADE"
    return "OK" if _RANK[actual] >= _RANK[required] else "INSUFFICIENT"
