"""Worked Example 2: version bump table."""

import pytest

from contract_diff.semver import actual_bump, status


@pytest.mark.parametrize(
    ("old", "new", "bump"),
    [
        ("1.2.0", "1.3.0", "minor"), ("1.2.0", "2.0.0", "major"), ("1.2.0", "1.2.1", "patch"),
        ("1.2.0", "1.2.0", "none"), ("1.2.0", "1.1.9", "downgrade"), ("1.2.0-rc.1", "1.2.0", "none"),
        ("v2.0.1", "2.1.0", "minor"), ("1.2", "1.3.0", "unparseable"), ("latest", "1.0.0", "unparseable"),
        (None, "1.0.0", "unparseable"),
    ],
)
def test_actual_bump(old: object, new: object, bump: str) -> None:
    assert actual_bump(old, new) == bump


@pytest.mark.parametrize(
    ("required", "actual", "expected"),
    [
        ("major", "minor", "INSUFFICIENT"), ("major", "major", "OK"), ("major", "patch", "INSUFFICIENT"),
        ("major", "none", "INSUFFICIENT"), ("minor", "minor", "OK"), ("minor", "patch", "INSUFFICIENT"),
        ("minor", "major", "OK"), ("none", "none", "OK"), ("none", "patch", "OK"),
        ("none", "downgrade", "DOWNGRADE"), ("major", "unparseable", "UNPARSEABLE"),
    ],
)
def test_status(required: str, actual: str, expected: str) -> None:
    assert status(required, actual) == expected
