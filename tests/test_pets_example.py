"""Worked Example 1 from the spec, with hand-derived expectations."""

from __future__ import annotations

import json
from collections import Counter
from pathlib import Path

from contract_diff.cli import main
from contract_diff.diff import run_diff
from contract_diff.report import render as rp
from tests.conftest import PETS_NEW, PETS_OLD

EXPECTED_FORWARD = [
    ("breaking", "PARAM_ADDED_REQUIRED", "GET /pets", "parameter query owner", "owner"),
    ("breaking", "PARAM_TYPE_CHANGED", "GET /pets", "parameter query limit", "integer->string"),
    ("breaking", "REQ_ENUM_VALUE_REMOVED", "POST /pets", "requestBody application/json $.status", "pending"),
    ("breaking", "REQ_RANGE_TIGHTENED", "POST /pets", "requestBody application/json $.name", "maxLength"),
    ("breaking", "SECURITY_ADDED", "POST /pets", "security", ""),
    ("breaking", "OP_REMOVED", "DELETE /pets/{petId}", "operation", ""),
    ("warning", "RESP_ENUM_VALUE_ADDED", "GET /pets", "response 200 application/json $[].status", "archived"),
    ("warning", "RESP_ENUM_VALUE_ADDED", "POST /pets", "response 201 application/json $.status", "archived"),
    ("warning", "RESP_ENUM_VALUE_ADDED", "GET /pets/{id}", "response 200 application/json $.status", "archived"),
    ("info", "OP_DEPRECATED", "GET /pets", "operation", ""),
    ("info", "REQ_PROP_ADDED_OPTIONAL", "POST /pets", "requestBody application/json $.tag", "tag"),
    ("info", "PATH_PARAM_RENAMED", "GET /pets/{id}", "parameter path position 1", "petId->id"),
    ("info", "RESP_STATUS_REMOVED", "GET /pets/{id}", "response 404", "404"),
]

EXPECTED_REVERSE = Counter(
    [("breaking", "PARAM_TYPE_CHANGED")]
    + [("warning", "PARAM_REMOVED"), ("warning", "REQ_PROP_REMOVED")]
    + [("info", "RESP_ENUM_VALUE_REMOVED")] * 3
    + [
        ("info", r)
        for r in (
            "REQ_RANGE_LOOSENED",
            "REQ_ENUM_VALUE_ADDED",
            "SECURITY_REMOVED",
            "PATH_PARAM_RENAMED",
            "RESP_STATUS_ADDED",
            "OP_ADDED",
        )
    ]
)

HEADLINE = (
    "13 changes: 6 breaking, 3 warnings, 4 info. 3 of 4 operations have breaking changes. "
    "Required version bump: major; 1.2.0 -> 1.3.0 is insufficient."
)


def test_forward_findings_exact() -> None:
    res = run_diff(PETS_OLD, PETS_NEW)
    got = [(f.severity, f.rule, f.operation, f.location, f.key) for f in res.findings]
    assert got == EXPECTED_FORWARD
    assert res.counts == {"breaking": 6, "warning": 3, "info": 4}
    assert res.affected == 3 and res.share == 0.75
    assert (res.required, res.actual, res.status) == ("major", "minor", "INSUFFICIENT")
    assert res.headline == HEADLINE


def test_reverse_findings() -> None:
    res = run_diff(PETS_NEW, PETS_OLD)
    assert len(res.findings) == 12
    assert Counter((f.severity, f.rule) for f in res.findings) == EXPECTED_REVERSE
    assert (res.required, res.actual, res.status) == ("major", "downgrade", "DOWNGRADE")


def test_gates_and_baseline(tmp_path: Path, capsys) -> None:  # type: ignore[no-untyped-def]
    old, new = str(PETS_OLD), str(PETS_NEW)
    assert main(["diff", old, new, "--fail-on", "breaking"]) == 3
    assert main(["diff", old, new, "--fail-on", "warning"]) == 3
    assert main(["diff", old, new]) == 0
    base = tmp_path / "b.json"
    assert main(["baseline", old, new, "--out", str(base)]) == 0
    capsys.readouterr()
    assert main(["diff", old, new, "--baseline", str(base), "--fail-on", "breaking"]) == 0
    assert capsys.readouterr().out.startswith("No changes after baseline")
    res = run_diff(PETS_OLD, PETS_NEW, baseline=base)
    assert res.baselined == 13 and not res.findings


def test_baseline_without_one_fingerprint(tmp_path: Path) -> None:
    full = run_diff(PETS_OLD, PETS_NEW).findings
    sec = next(f for f in full if f.rule == "SECURITY_ADDED")
    prints = sorted({f.fingerprint for f in full} - {sec.fingerprint})
    base = tmp_path / "b.json"
    base.write_text(json.dumps({"version": 1, "fingerprints": prints}), encoding="utf-8")
    res = run_diff(PETS_OLD, PETS_NEW, baseline=base)
    assert [f.rule for f in res.findings] == ["SECURITY_ADDED"]
    args = ["diff", str(PETS_OLD), str(PETS_NEW), "--baseline", str(base), "--fail-on", "breaking"]
    assert main(args) == 3


def test_ignore_six_rules() -> None:
    ignore = [
        "OP_REMOVED",
        "PARAM_ADDED_REQUIRED",
        "PARAM_TYPE_CHANGED",
        "REQ_ENUM_VALUE_REMOVED",
        "REQ_RANGE_TIGHTENED",
        "SECURITY_ADDED",
    ]
    res = run_diff(PETS_OLD, PETS_NEW, ignore)
    assert len(res.findings) == 7 and res.ignored == 6
    assert res.counts == {"breaking": 0, "warning": 3, "info": 4}
    args = ["diff", str(PETS_OLD), str(PETS_NEW)] + [x for r in ignore for x in ("--ignore", r)]
    assert main(args + ["--fail-on", "breaking"]) == 0
    assert main(args + ["--fail-on", "warning"]) == 3
    assert main(["diff", str(PETS_OLD), str(PETS_NEW), "--ignore", "NOPE"]) == 2


def test_cli_misc(tmp_path: Path, capsys) -> None:  # type: ignore[no-untyped-def]
    old, new = str(PETS_OLD), str(PETS_NEW)
    assert main(["diff", old, new, "--out", "x", "--out-dir", "y"]) == 2
    assert main(["bump", old, new]) == 0
    out = capsys.readouterr().out
    assert "Required bump: major" in out and "Actual bump: minor" in out and "INSUFFICIENT" in out
    assert main(["ops", old]) == 0
    assert len([ln for ln in capsys.readouterr().out.splitlines() if ln.strip()]) == 4
    assert main(["diff", old, new, "--out-dir", str(tmp_path), "--formats", "md,json,csv"]) == 0
    base = tmp_path / "new"
    for name in ("report.md", "report.json", "report.csv", "changelog.md", "tables/findings.csv"):
        assert (base / name).read_text(encoding="utf-8").strip()
    assert main(["sample", "--out", str(tmp_path / "s")]) == 0
    assert main(["validate", str(tmp_path / "s" / "pets" / "old.json")]) == 0
    assert main(["rules", "--format", "csv"]) == 0
    capsys.readouterr()
    assert main(["diff", old, new, "--format", "github"]) == 0
    assert capsys.readouterr().out.count("::") >= 13 * 2


def test_deterministic_reports() -> None:
    a, b = run_diff(PETS_OLD, PETS_NEW), run_diff(PETS_OLD, PETS_NEW)
    for fn in (rp.render_text, rp.render_markdown, rp.render_json, rp.render_csv, rp.render_changelog):
        assert fn(a) == fn(b) and "\r" not in fn(a)
