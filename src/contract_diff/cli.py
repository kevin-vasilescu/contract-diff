"""Command-line interface."""

from __future__ import annotations

import argparse
import csv
import io
import json
import sys
from collections.abc import Callable, Sequence
from pathlib import Path

from contract_diff import __version__
from contract_diff.baseline import baseline_text
from contract_diff.diff import Result, run_diff
from contract_diff.loader import load_spec
from contract_diff.models import SpecError
from contract_diff.normalize import build_model
from contract_diff.report import render as rp
from contract_diff.rules import load_rules
from contract_diff.samples import write_samples

FORMATS: dict[str, Callable[[Result], str]] = {
    "text": rp.render_text,
    "md": rp.render_markdown,
    "json": rp.render_json,
    "csv": rp.render_csv,
    "github": rp.render_github,
}
EXT = {"md": "md", "json": "json", "csv": "csv", "text": "txt"}


def _parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="contractdiff", description="Detect breaking changes between OpenAPI specs.")
    p.add_argument("--version", action="version", version=f"contractdiff {__version__}")
    sub = p.add_subparsers(dest="command", required=True)
    d = sub.add_parser("diff", help="compare two specs")
    d.add_argument("old")
    d.add_argument("new")
    d.add_argument("--fail-on", choices=["breaking", "warning", "none"], default="none")
    d.add_argument("--ignore", action="append", default=[], metavar="RULE")
    d.add_argument("--baseline")
    d.add_argument("--format", choices=sorted(FORMATS), default="text")
    d.add_argument("--out")
    d.add_argument("--out-dir")
    d.add_argument("--formats", default="md,json,csv")
    d.add_argument("--name")
    o = sub.add_parser("ops", help="list operations")
    o.add_argument("spec")
    o.add_argument("--format", choices=["text", "csv", "json"], default="text")
    b = sub.add_parser("bump", help="show required and actual version bump")
    b.add_argument("old")
    b.add_argument("new")
    bl = sub.add_parser("baseline", help="write a baseline file")
    bl.add_argument("old")
    bl.add_argument("new")
    bl.add_argument("--out", required=True)
    v = sub.add_parser("validate", help="load and normalize specs")
    v.add_argument("specs", nargs="+")
    s = sub.add_parser("sample", help="write the sample API pairs")
    s.add_argument("--out", required=True)
    r = sub.add_parser("rules", help="print the rule table")
    r.add_argument("--format", choices=["text", "md", "csv"], default="text")
    return p


def _write(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8", newline="\n")


def _diff(ns: argparse.Namespace, parser: argparse.ArgumentParser) -> int:
    unknown = [r for r in ns.ignore if r not in load_rules()]
    if unknown:
        parser.error(f"unknown rule id: {unknown[0]}")
    if ns.out and ns.out_dir:
        parser.error("--out and --out-dir cannot be used together")
    chosen = [x.strip() for x in ns.formats.split(",") if x.strip()]
    bad = [x for x in chosen if x not in EXT]
    if bad:
        parser.error(f"unsupported format in --formats: {bad[0]} (use md, json, csv or text)")
    res = run_diff(ns.old, ns.new, ns.ignore, ns.baseline)
    if ns.out_dir:
        base = Path(ns.out_dir) / (ns.name or Path(ns.new).stem)
        for fmt in chosen:
            _write(base / f"report.{EXT[fmt]}", FORMATS[fmt](res))
        _write(base / "changelog.md", rp.render_changelog(res))
        _write(base / "tables" / "findings.csv", rp.render_csv(res))
        _write(base / "tables" / "operations.csv", rp.render_operations_csv(res))
        _write(base / "tables" / "rules.csv", rp.render_rules_csv())
        print(res.headline)
    else:
        text = FORMATS[ns.format](res)
        if ns.out:
            _write(Path(ns.out), text)
            print(res.headline)
        else:
            sys.stdout.write(text)
    c = res.counts
    if ns.fail_on == "breaking" and c["breaking"]:
        return 3
    if ns.fail_on == "warning" and (c["breaking"] or c["warning"]):
        return 3
    return 0


def _ops(ns: argparse.Namespace) -> int:
    model = build_model(load_spec(ns.spec))
    rows = [
        [o.method, o.npath, o.operation_id or "", str(o.deprecated).lower(), "open" if o.is_open else "secured", str(len(o.params))]
        for _, o in sorted(model.ops.items(), key=lambda kv: (kv[0][1], kv[0][0]))
    ]
    head = ["method", "path", "operationId", "deprecated", "access", "parameters"]
    if ns.format == "json":
        print(json.dumps([dict(zip(head, r, strict=True)) for r in rows], indent=2, sort_keys=True))
    elif ns.format == "csv":
        buf = io.StringIO()
        w = csv.writer(buf, lineterminator="\n")
        w.writerow(head)
        w.writerows(rows)
        sys.stdout.write(buf.getvalue())
    else:
        for r in rows:
            print("  ".join([r[0].ljust(7), r[1], f"id={r[2] or '-'}", f"deprecated={r[3]}", r[4], f"params={r[5]}"]))
    return 0


def _run(ns: argparse.Namespace, parser: argparse.ArgumentParser) -> int:
    if ns.command == "diff":
        return _diff(ns, parser)
    if ns.command == "ops":
        return _ops(ns)
    if ns.command == "bump":
        res = run_diff(ns.old, ns.new)
        print(f"Required bump: {res.required}\nActual bump: {res.actual}\nStatus: {res.status}")
        return 0
    if ns.command == "baseline":
        res = run_diff(ns.old, ns.new)
        _write(Path(ns.out), baseline_text(res.findings))
        print(f"Wrote {len(res.findings)} fingerprints to {Path(ns.out).name}")
        return 0
    if ns.command == "validate":
        failed = 0
        for spec in ns.specs:
            try:
                build_model(load_spec(spec))
                print(f"OK {spec}")
            except SpecError as exc:
                failed += 1
                print(f"PROBLEM {spec}: {exc}")
        return 1 if failed else 0
    if ns.command == "sample":
        files = write_samples(Path(ns.out))
        print(f"Wrote {len(files)} files to {ns.out}")
        return 0
    renderers = {"text": rp.render_rules_text, "md": rp.render_rules_md, "csv": rp.render_rules_csv}
    sys.stdout.write(renderers[ns.format]())
    return 0


def main(argv: Sequence[str] | None = None) -> int:
    """Run the CLI and return the exit code (0 ok, 1 data, 2 usage, 3 gate)."""
    parser = _parser()
    try:
        ns = parser.parse_args(argv)
        return _run(ns, parser)
    except SystemExit as exc:
        return exc.code if isinstance(exc.code, int) else 0
    except SpecError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1
