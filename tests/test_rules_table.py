"""The rule table is the single source of truth."""

from __future__ import annotations

from contract_diff.rules import fingerprint, load_rules

SEVERITIES = {"breaking", "warning", "info"}


def test_table_shape() -> None:
    rules = load_rules()
    assert len(rules) == 60
    assert all(r.severity in SEVERITIES for r in rules.values())


def test_direction_rule_for_every_schema_kind() -> None:
    rules = load_rules()
    pairs = [
        ("PROP_ADDED_REQUIRED", "breaking", "info"),
        ("PROP_REMOVED", "warning", "breaking"),
        ("ENUM_VALUE_ADDED", "info", "warning"),
        ("RANGE_TIGHTENED", "breaking", "info"),
        ("NULLABLE_ADDED", "info", "breaking"),
        ("VARIANT_REMOVED", "breaking", "info"),
    ]
    for kind, req, res in pairs:
        assert rules["REQ_" + kind].severity == req
        assert rules["RESP_" + kind].severity == res
    assert "REQ_TYPE_NARROWED" not in rules and "RESP_TYPE_WIDENED" not in rules


def test_fingerprint_is_stable_hex16() -> None:
    fp = fingerprint("OP_REMOVED", "DELETE", "/pets/{}", "operation", "")
    assert fp == fingerprint("OP_REMOVED", "DELETE", "/pets/{}", "operation", "")
    assert len(fp) == 16 and int(fp, 16) >= 0
