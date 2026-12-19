"""End-to-end comparison of two specs."""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from contract_diff.baseline import load_baseline
from contract_diff.loader import load_spec
from contract_diff.models import SEVERITIES, Finding, SpecError
from contract_diff.normalize import Model, Operation, build_model
from contract_diff.rules import load_rules, make_finding, sort_key
from contract_diff.schemas import SchemaDiffer, view
from contract_diff.semver import actual_bump, status


def _compare_ops(old: Operation, new: Operation, out: list[Finding]) -> None:
    label = new.label

    def emit(rule: str, loc: str, key: str = "", sev: str | None = None) -> None:
        out.append(make_finding(rule, label, new.method, new.npath, loc, key, sev))

    if new.deprecated and not old.deprecated:
        emit("OP_DEPRECATED", "operation")
    if old.operation_id and new.operation_id and old.operation_id != new.operation_id:
        emit("OPERATION_ID_CHANGED", "operation", f"{old.operation_id}->{new.operation_id}")
    _params(old, new, emit)
    _body(old, new, emit)
    _responses(old, new, emit)
    if old.is_open and not new.is_open:
        emit("SECURITY_ADDED", "security")
    elif new.is_open and not old.is_open:
        emit("SECURITY_REMOVED", "security")
    elif not old.is_open and old.alternatives != new.alternatives:
        emit("SECURITY_CHANGED", "security")


def _root_types(old: Any, new: Any, ro: dict[str, Any], rn: dict[str, Any]) -> tuple[str, str] | None:
    ov, nv = view(old, ro), view(new, rn)
    if ov.types and nv.types and ov.types != nv.types:
        return "|".join(ov.types), "|".join(nv.types)
    return None


def _params(old: Operation, new: Operation, emit: Any) -> None:
    for key in old.params.keys() | new.params.keys():
        o, n = old.params.get(key), new.params.get(key)
        if o is None and n is not None:
            emit("PARAM_ADDED_REQUIRED" if n.required else "PARAM_ADDED_OPTIONAL", n.location, n.name)
        elif n is None and o is not None:
            emit("PARAM_REMOVED", o.location, o.name)
        elif o is not None and n is not None:
            if key[0] == "path" and o.name != n.name:
                emit("PATH_PARAM_RENAMED", n.location, f"{o.name}->{n.name}")
            if n.required and not o.required:
                emit("PARAM_BECAME_REQUIRED", n.location, n.name)
            elif o.required and not n.required:
                emit("PARAM_BECAME_OPTIONAL", n.location, n.name)
            _param_schema(o, n, emit)


def _param_schema(o: Any, n: Any, emit: Any) -> None:
    changed = _root_types(o.schema, n.schema, _ROOTS["old"], _ROOTS["new"])
    if changed:
        old_t, new_t = changed
        widened = old_t == "integer" and new_t == "number"
        emit("PARAM_TYPE_WIDENED" if widened else "PARAM_TYPE_CHANGED", n.location, f"{old_t}->{new_t}")
        return
    d = SchemaDiffer(_ROOTS["old"], _ROOTS["new"], "request", lambda r, loc, k: emit(r, loc, k))
    d.compare(o.schema, n.schema, f"{n.location} $")


_ROOTS: dict[str, dict[str, Any]] = {"old": {}, "new": {}}


def _body(old: Operation, new: Operation, emit: Any) -> None:
    o, n = old.body, new.body
    if o is None and n is not None:
        emit("REQBODY_ADDED_REQUIRED" if n.required else "REQBODY_ADDED_OPTIONAL", "requestBody")
        return
    if n is None and o is not None:
        emit("REQBODY_REMOVED", "requestBody")
        return
    if o is None or n is None:
        return
    if n.required and not o.required:
        emit("REQBODY_BECAME_REQUIRED", "requestBody")
    elif o.required and not n.required:
        emit("REQBODY_BECAME_OPTIONAL", "requestBody")
    for mt in o.media.keys() - n.media.keys():
        emit("REQBODY_MEDIA_TYPE_REMOVED", "requestBody", mt)
    for mt in n.media.keys() - o.media.keys():
        emit("REQBODY_MEDIA_TYPE_ADDED", "requestBody", mt)
    d = SchemaDiffer(_ROOTS["old"], _ROOTS["new"], "request", lambda r, loc, k: emit(r, loc, k))
    for mt in o.media.keys() & n.media.keys():
        d.compare(o.media[mt], n.media[mt], f"requestBody {mt} $")


def _responses(old: Operation, new: Operation, emit: Any) -> None:
    d = SchemaDiffer(_ROOTS["old"], _ROOTS["new"], "response", lambda r, loc, k: emit(r, loc, k))
    for st in old.responses.keys() | new.responses.keys():
        if st not in new.responses:
            sev = "breaking" if st.startswith("2") else "info"
            emit("RESP_STATUS_REMOVED", f"response {st}", st, sev)
        elif st not in old.responses:
            emit("RESP_STATUS_ADDED", f"response {st}", st)
        else:
            o, n = old.responses[st], new.responses[st]
            for mt in o.keys() - n.keys():
                emit("RESP_MEDIA_TYPE_REMOVED", f"response {st}", mt)
            for mt in n.keys() - o.keys():
                emit("RESP_MEDIA_TYPE_ADDED", f"response {st}", mt)
            for mt in o.keys() & n.keys():
                d.compare(o[mt], n[mt], f"response {st} {mt} $")


def diff_models(old: Model, new: Model) -> list[Finding]:
    """Return all findings between two normalized models, sorted."""
    _ROOTS["old"], _ROOTS["new"] = old.root, new.root
    out: list[Finding] = []
    for key in old.ops.keys() - new.ops.keys():
        op = old.ops[key]
        out.append(make_finding("OP_REMOVED", op.label, op.method, op.npath, "operation"))
    for key in new.ops.keys() - old.ops.keys():
        op = new.ops[key]
        out.append(make_finding("OP_ADDED", op.label, op.method, op.npath, "operation"))
    for key in old.ops.keys() & new.ops.keys():
        _compare_ops(old.ops[key], new.ops[key], out)
    return sorted(out, key=sort_key)


@dataclass
class Result:
    """The outcome of a diff run."""

    old: Model
    new: Model
    findings: list[Finding]
    ignored: int = 0
    baselined: int = 0
    counts: dict[str, int] = field(default_factory=dict)
    affected: int = 0
    share: float | None = None
    required: str = "none"
    actual: str = "none"
    status: str = "OK"
    headline: str = ""


def _plural(n: int, one: str, many: str) -> str:
    return f"{n} {one if n == 1 else many}"


def headline(res: Result) -> str:
    """Build the plain-English headline."""
    total = len(res.findings)
    if total == 0:
        return "No changes after baseline" if res.baselined else "No changes"
    c = res.counts
    text = (
        f"{_plural(total, 'change', 'changes')}: {c['breaking']} breaking, "
        f"{_plural(c['warning'], 'warning', 'warnings')}, {c['info']} info."
    )
    if c["breaking"]:
        text += f" {res.affected} of {len(res.old.ops)} operations have breaking changes."
    ov, nv = res.old.version, res.new.version
    verdict = {
        "OK": "is sufficient",
        "INSUFFICIENT": "is insufficient",
        "DOWNGRADE": "is a downgrade",
        "UNPARSEABLE": "cannot be compared",
    }[res.status]
    text += f" Required version bump: {res.required}; {ov} -> {nv} {verdict}."
    return text


def run_diff(
    old_path: str | Path,
    new_path: str | Path,
    ignore: list[str] | None = None,
    baseline: str | Path | None = None,
) -> Result:
    """Load two specs and compare them, applying ignore and baseline filters."""
    ignore = ignore or []
    unknown = [r for r in ignore if r not in load_rules()]
    if unknown:
        raise SpecError(f"unknown rule id: {unknown[0]}")
    old = build_model(load_spec(old_path))
    new = build_model(load_spec(new_path))
    return summarize(old, new, ignore, load_baseline(baseline) if baseline else set())


def summarize(old: Model, new: Model, ignore: list[str], baseline: set[str]) -> Result:
    """Filter findings and compute counts, bump and headline."""
    findings = diff_models(old, new)
    kept = [f for f in findings if f.rule not in ignore]
    ignored = len(findings) - len(kept)
    final = [f for f in kept if f.fingerprint not in baseline]
    res = Result(old, new, final, ignored, len(kept) - len(final))
    res.counts = {s: sum(1 for f in final if f.severity == s) for s in SEVERITIES}
    res.affected = len({(f.method, f.npath) for f in final if f.severity == "breaking"})
    res.share = res.affected / len(old.ops) if old.ops else None
    res.required = "major" if res.counts["breaking"] else "minor" if final else "none"
    res.actual = actual_bump(old.version, new.version)
    res.status = status(res.required, res.actual)
    res.headline = headline(res)
    return res
