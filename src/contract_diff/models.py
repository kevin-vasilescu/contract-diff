"""Shared data types."""

from __future__ import annotations

from dataclasses import dataclass

SEVERITIES = ("breaking", "warning", "info")


class SpecError(Exception):
    """A data or validation error with a user-friendly message."""


@dataclass(frozen=True)
class Finding:
    """One detected change."""

    rule: str
    severity: str
    operation: str
    location: str
    key: str
    message: str
    fingerprint: str
    method: str
    npath: str

    def as_dict(self) -> dict[str, str]:
        """Return the public fields as a dictionary."""
        return {
            "rule": self.rule,
            "severity": self.severity,
            "operation": self.operation,
            "location": self.location,
            "key": self.key,
            "message": self.message,
            "fingerprint": self.fingerprint,
        }
