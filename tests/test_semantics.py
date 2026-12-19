"""Worked Examples 3-5: normalization, security and schema semantics (hand-derived)."""

from __future__ import annotations

import pytest

from contract_diff.models import SpecError
from contract_diff.normalize import build_model, media_type, normalize_path
from tests.conftest import body, findings, make_spec, resp


def test_path_normalization() -> None:
    assert normalize_path("/pets/{petId}") == "/pets/{}"
    assert normalize_path("/a/{x}/b/{y}") == "/a/{}/b/{}"
    spec = make_spec()
    spec["paths"] = {"/a/{x}": {"get": {}}, "/a/{y}": {"get": {}}}
    with pytest.raises(SpecError, match="ambiguous"):
        build_model(spec)


def test_media_type_and_header_case() -> None:
    assert media_type("application/json; charset=utf-8") == media_type("Application/JSON")
    p1 = {"name": "X-Trace", "in": "header", "schema": {"type": "string"}}
    p2 = {"name": "x-trace", "in": "header", "schema": {"type": "string"}}
    assert findings(make_spec(parameters=[p1]), make_spec(parameters=[p2])) == []


def test_path_level_param_overridden_counts_once() -> None:
    spec = make_spec(parameters=[{"name": "q", "in": "query", "schema": {"type": "string"}}])
    spec["paths"]["/x"]["parameters"] = [{"name": "q", "in": "query", "schema": {"type": "string"}}]
    assert len(build_model(spec).ops[("GET", "/x")].params) == 1


A = [{"a": []}]


@pytest.mark.parametrize(
    ("old", "new", "expected"),
    [
        (None, A, [("SECURITY_ADDED", "breaking")]),
        (A, [], [("SECURITY_REMOVED", "info")]),
        (A, [{"a": []}, {"b": []}], [("SECURITY_CHANGED", "warning")]),
        (A, [{"a": ["read"]}], []),
        (A, [{"a": []}, {}], [("SECURITY_REMOVED", "info")]),
    ],
)
def test_security_cases(old, new, expected) -> None:  # type: ignore[no-untyped-def]
    o = make_spec() if old is None else make_spec(security=old)
    n = make_spec(security=new)
    assert [(r, s) for r, s, _, _ in findings(o, n)] == expected


def test_document_level_security() -> None:
    old = make_spec()
    old["paths"]["/y"] = {
        "get": {"responses": {"200": {"description": "ok"}}},
        "post": {"security": [], "responses": {"200": {"description": "ok"}}},
    }
    new = {**old, "security": [{"a": []}]}
    got = [r for r, _, _, _ in findings(old, new)]
    assert got == ["SECURITY_ADDED", "SECURITY_ADDED"]


def _req(schema: dict) -> dict:  # type: ignore[type-arg]
    return make_spec(requestBody=body(schema))


@pytest.mark.parametrize(
    ("kw", "old", "new", "rule"),
    [
        ("maxLength", 50, 20, "REQ_RANGE_TIGHTENED"),
        ("maxLength", 50, 60, "REQ_RANGE_LOOSENED"),
        ("maxLength", None, 20, "REQ_RANGE_TIGHTENED"),
        ("maxLength", 20, None, "REQ_RANGE_LOOSENED"),
        ("minimum", 0, 5, "REQ_RANGE_TIGHTENED"),
        ("minimum", 5, 0, "REQ_RANGE_LOOSENED"),
    ],
)
def test_range_semantics(kw: str, old: int | None, new: int | None, rule: str) -> None:
    def schema(v: int | None) -> dict:  # type: ignore[type-arg]
        return {"type": "string"} | ({} if v is None else {kw: v})

    assert findings(_req(schema(old)), _req(schema(new))) == [
        (rule, "breaking" if "TIGHT" in rule else "info", "requestBody application/json $", kw)
    ]


def test_range_equal_and_two_keywords() -> None:
    s = {"type": "integer", "minimum": 0, "maximum": 10}
    assert findings(_req(s), _req(dict(s))) == []
    assert len(findings(_req(s), _req({"type": "integer", "minimum": 1, "maximum": 5}))) == 2


def test_type_direction() -> None:
    i, n, s = {"type": "integer"}, {"type": "number"}, {"type": "string"}
    assert findings(_req(i), _req(n))[0][:2] == ("REQ_TYPE_WIDENED", "info")
    assert findings(make_spec(responses=resp(i)), make_spec(responses=resp(n)))[0][:2] == ("RESP_TYPE_CHANGED", "breaking")
    assert findings(_req(n), _req(i))[0][:2] == ("REQ_TYPE_CHANGED", "breaking")
    assert findings(make_spec(responses=resp(n)), make_spec(responses=resp(i)))[0][:2] == ("RESP_TYPE_NARROWED", "info")
    deep = {"type": "object", "properties": {"a": {"type": "string"}}}
    assert [f[0] for f in findings(_req(s), _req({"type": "integer", "minimum": 1}))] == ["REQ_TYPE_CHANGED"]
    assert [f[0] for f in findings(_req(deep), _req(s))] == ["REQ_TYPE_CHANGED"]


def test_nullable_variants_allof_and_cycles() -> None:
    plain, nul = {"type": "string"}, {"type": ["string", "null"]}
    assert findings(make_spec(responses=resp(plain)), make_spec(responses=resp(nul)))[0][:2] == ("RESP_NULLABLE_ADDED", "breaking")
    assert findings(_req(nul), _req(plain))[0][:2] == ("REQ_NULLABLE_REMOVED", "breaking")
    v1, v2 = {"type": "string"}, {"type": "integer"}
    got = findings(_req({"oneOf": [v1]}), _req({"oneOf": [v1, v2]}))
    assert [(r, s) for r, s, _, _ in got] == [("REQ_VARIANT_ADDED", "info")]
    merged = {"allOf": [{"type": "object", "properties": {"a": {"type": "string"}}}, {"required": ["a"]}]}
    flat = {"type": "object", "required": ["a"], "properties": {"a": {"type": "string"}}}
    assert findings(_req(merged), _req(flat)) == []
    node = {"type": "object", "properties": {"next": {"$ref": "#/components/schemas/N"}, "v": {"type": "integer"}}}
    old, new = _req({"$ref": "#/components/schemas/N"}), _req({"$ref": "#/components/schemas/N"})
    old["components"] = {"schemas": {"N": node}}
    changed = {**node, "properties": {**node["properties"], "v": {"type": "string"}}}
    new["components"] = {"schemas": {"N": changed}}
    got = findings(old, new)
    assert got == [("REQ_TYPE_CHANGED", "breaking", "requestBody application/json $.v", "integer->string")]


def test_noop_mutations() -> None:
    old = make_spec(summary="a", description="d")
    new = make_spec(summary="b", description="e")
    new["info"]["title"] = "Other"
    new["x-extra"] = {"a": 1}
    assert findings(old, new) == []
