"""Baseline files: sets of finding fingerprints."""

from __future__ import annotations

import json
from pathlib import Path

from contract_diff.models import Finding, SpecError


def load_baseline(path: str | Path) -> set[str]:
    """Read a baseline file and return its fingerprints."""
    p = Path(path)
    try:
        data = json.loads(p.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise SpecError(f"cannot read baseline {p.name}") from exc
    prints = data.get("fingerprints") if isinstance(data, dict) else None
    if (
        not isinstance(data, dict)
        or data.get("version") != 1
        or not isinstance(prints, list)
        or not all(isinstance(x, str) for x in prints)
    ):
        raise SpecError(f"{p.name} is not a valid baseline file")
    return set(prints)


def baseline_text(findings: list[Finding]) -> str:
    """Serialize findings as baseline JSON."""
    prints = sorted({f.fingerprint for f in findings})
    return json.dumps({"version": 1, "fingerprints": prints}, indent=2) + "\n"
