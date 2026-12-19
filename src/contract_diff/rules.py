"""The rule table (data/rules.csv is the single source of truth)."""

from __future__ import annotations

import csv
import hashlib
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

from contract_diff.models import Finding, SEVERITIES

RULES_CSV = Path(__file__).parent / "data" / "rules.csv"


@dataclass(frozen=True)
class Rule:
    """One row of the rule table."""

    rule: str
    severity: str
    scope: str
    description: str


@lru_cache(maxsize=1)
def load_rules() -> dict[str, Rule]:
    """Load the rule table keyed by rule id."""
    with RULES_CSV.open(encoding="utf-8", newline="") as fh:
        return {r["rule"]: Rule(**r) for r in csv.DictReader(fh)}


def severity_rank(severity: str) -> int:
    """Return the sort rank of a severity."""
    return SEVERITIES.index(severity)


def fingerprint(rule: str, method: str, npath: str, location: str, key: str) -> str:
    """Return the stable 16-hex-character fingerprint of a finding."""
    text = f"{rule}|{method} {npath}|{location}|{key}"
    return hashlib.sha256(text.encode("utf-8")).hexdigest()[:16]


def make_finding(
    rule: str,
    operation: str,
    method: str,
    npath: str,
    location: str,
    key: str = "",
    severity: str | None = None,
) -> Finding:
    """Build a finding for a rule, taking severity from the table by default."""
    table = load_rules()[rule]
    sev = severity or table.severity
    suffix = f" [{key}]" if key else ""
    message = f"{operation}: {table.description} at {location}{suffix}"
    return Finding(
        rule=rule,
        severity=sev,
        operation=operation,
        location=location,
        key=key,
        message=message,
        fingerprint=fingerprint(rule, method, npath, location, key),
        method=method,
        npath=npath,
    )


def sort_key(f: Finding) -> tuple[int, str, str, str, str, str]:
    """Return the documented ordering key of a finding."""
    return (severity_rank(f.severity), f.npath, f.method, f.rule, f.location, f.key)
