"""Text, Markdown, JSON, CSV, GitHub and changelog renderers (deterministic)."""

from __future__ import annotations

import csv
import io
import json

from contract_diff import __version__
from contract_diff.diff import Result
from contract_diff.models import SEVERITIES, Finding
from contract_diff.rules import load_rules

LIMITATIONS = (
    "Findings are review prompts derived from a documented rule table, not proof that clients "
    "will or will not break. The tool compares contracts, not behavior. Severities encode common "
    "conventions that your consumers may weigh differently. Response headers, links, callbacks, "
    "webhooks, servers, additionalProperties, exclusiveMinimum/exclusiveMaximum, format, pattern, "
    "discriminators and security scopes are ignored. Only local $refs are resolved."
)


def _group(res: Result, severity: str) -> list[Finding]:
    return [f for f in res.findings if f.severity == severity]


def _counters(res: Result) -> str:
    return f"Ignored: {res.ignored}. Baselined: {res.baselined}."


def _line(f: Finding) -> str:
    key = f" [{f.key}]" if f.key else ""
    return f"{f.rule} {f.operation} - {f.location}{key}"


def render_text(res: Result) -> str:
    """Render the plain-text report."""
    lines = [res.headline, ""]
    for sev in SEVERITIES:
        group = _group(res, sev)
        if group:
            lines.append(f"{sev.upper()} ({len(group)})")
            lines.extend(f"  {_line(f)}" for f in group)
            lines.append("")
    lines.append(_counters(res))
    return "\n".join(lines) + "\n"


def _version_block(res: Result) -> str:
    return (
        f"Old version: {res.old.version}; new version: {res.new.version}; "
        f"required bump: {res.required}; actual bump: {res.actual}; status: {res.status}."
    )


def render_markdown(res: Result) -> str:
    """Render the Markdown report."""
    out = ["# contract-diff report", ""]
    out += [
        f"- Old: {res.old.title} {res.old.version} ({len(res.old.ops)} operations)",
        f"- New: {res.new.title} {res.new.version} ({len(res.new.ops)} operations)",
        f"- {_counters(res)}",
        "",
        f"**{res.headline}**",
        "",
        "## Version check",
        "",
        _version_block(res),
        "",
    ]
    for sev in SEVERITIES:
        group = _group(res, sev)
        if not group:
            continue
        out += [f"## {sev.capitalize()} ({len(group)})", ""]
        current = None
        for f in group:
            if f.operation != current:
                current = f.operation
                out += [f"### {f.operation}", ""]
            key = f" (`{f.key}`)" if f.key else ""
            out.append(f"- `{f.rule}`: {f.location}{key}")
        out.append("")
    out += ["## Summary by rule", "", "| Rule | Count |", "| --- | --- |"]
    rules: dict[str, int] = {}
    for f in res.findings:
        rules[f.rule] = rules.get(f.rule, 0) + 1
    out += [f"| {r} | {n} |" for r, n in sorted(rules.items())]
    out += ["", "## Assumptions and limitations", "", LIMITATIONS, ""]
    return "\n".join(out)


def render_json(res: Result) -> str:
    """Render the JSON report with sorted keys."""
    doc = {
        "tool": "contract-diff",
        "tool_version": __version__,
        "headline": res.headline,
        "old": {"title": res.old.title, "version": res.old.version, "operations": len(res.old.ops)},
        "new": {"title": res.new.title, "version": res.new.version, "operations": len(res.new.ops)},
        "counts": {"total": len(res.findings), **res.counts},
        "counters": {"ignored": res.ignored, "baselined": res.baselined},
        "affected_operations": res.affected,
        "affected_share": res.share,
        "version_check": {"required": res.required, "actual": res.actual, "status": res.status},
        "findings": [f.as_dict() for f in res.findings],
        "limitations": LIMITATIONS,
    }
    return json.dumps(doc, indent=2, sort_keys=True) + "\n"


def _csv(header: list[str], rows: list[list[str]]) -> str:
    buf = io.StringIO()
    w = csv.writer(buf, lineterminator="\n")
    w.writerow(header)
    w.writerows(rows)
    return buf.getvalue()


def render_csv(res: Result) -> str:
    """Render the findings table as CSV."""
    head = ["severity", "rule", "operation", "location", "key", "fingerprint", "message"]
    rows = [[f.severity, f.rule, f.operation, f.location, f.key, f.fingerprint, f.message] for f in res.findings]
    return _csv(head, rows)


def render_operations_csv(res: Result) -> str:
    """Render per-operation counts as CSV."""
    counts: dict[str, dict[str, int]] = {}
    for f in res.findings:
        counts.setdefault(f.operation, {s: 0 for s in SEVERITIES})[f.severity] += 1
    rows = [[op, *[str(c[s]) for s in SEVERITIES]] for op, c in sorted(counts.items())]
    return _csv(["operation", *SEVERITIES], rows)


def render_rules_csv() -> str:
    """Render the rule table as CSV."""
    return _csv(
        ["rule", "severity", "scope", "description"],
        [[r.rule, r.severity, r.scope, r.description] for r in load_rules().values()],
    )


def render_rules_text() -> str:
    """Render the rule table as aligned text."""
    return "\n".join(f"{r.severity:<9}{r.rule:<30}{r.description}" for r in load_rules().values()) + "\n"


def render_rules_md() -> str:
    """Render the rule table as Markdown."""
    lines = ["| Rule | Severity | Scope | Description |", "| --- | --- | --- | --- |"]
    lines += [f"| {r.rule} | {r.severity} | {r.scope} | {r.description} |" for r in load_rules().values()]
    return "\n".join(lines) + "\n"


def _escape(text: str) -> str:
    return text.replace("%", "%25").replace("\r", "%0D").replace("\n", "%0A")


def render_github(res: Result) -> str:
    """Render one workflow command per finding."""
    level = {"breaking": "error", "warning": "warning", "info": "notice"}
    lines = [f"::{level[f.severity]} title={f.rule}::{_escape(f.message)}" for f in res.findings]
    return "".join(line + "\n" for line in lines)


def render_changelog(res: Result) -> str:
    """Render a human changelog grouped by operation."""
    sections = [
        ("Breaking changes", ("breaking",)),
        ("Deprecations and warnings", ("warning",)),
        ("Additions and other changes", ("info",)),
    ]
    out = ["# Changelog", "", res.headline, ""]
    for title, sevs in sections:
        group = [f for f in res.findings if f.severity in sevs]
        if not group:
            continue
        out += [f"## {title}", ""]
        current = None
        for f in group:
            if f.operation != current:
                current = f.operation
                out += [f"### {f.operation}", ""]
            out.append(f"- {f.message}.")
        out.append("")
    return "\n".join(out)
