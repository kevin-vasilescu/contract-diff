"""Worked Example 7: robustness of loading."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from contract_diff import loader
from contract_diff.loader import load_spec, parse_text
from contract_diff.models import SpecError
from contract_diff.normalize import build_model
from tests.conftest import findings, make_spec

YAML_SPEC = """openapi: 3.0.3
info: {title: T, version: 1.0.0}
paths:
  /x:
    get:
      responses:
        200: {description: ok}
"""


def test_yaml_integer_status_becomes_string() -> None:
    model = build_model(parse_text(YAML_SPEC))
    assert list(model.ops[("GET", "/x")].responses) == ["200"]


def test_alias_bomb_rejected_quickly() -> None:
    lines = ["a0: &a0 [x, x, x, x, x, x, x, x, x, x]"]
    for i in range(1, 12):
        refs = ", ".join([f"*a{i - 1}"] * 10)
        lines.append(f"a{i}: &a{i} [{refs}]")
    text = "openapi: 3.0.3\n" + "\n".join(lines) + "\n"
    with pytest.raises(SpecError, match="alias expansion bomb"):
        parse_text(text)


def test_size_cap(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(loader, "MAX_BYTES", 100)
    big = tmp_path / "big.json"
    big.write_text(json.dumps(make_spec()), encoding="utf-8")
    with pytest.raises(SpecError, match="larger than"):
        load_spec(big)


def test_swagger2_and_bad_root() -> None:
    with pytest.raises(SpecError, match="convert it to OpenAPI 3"):
        parse_text('{"swagger": "2.0"}')
    with pytest.raises(SpecError):
        parse_text("[1, 2]")
    with pytest.raises(SpecError):
        parse_text('{"openapi": "4.0.0"}')


def test_external_and_missing_refs() -> None:
    spec = make_spec(requestBody={"content": {"application/json": {"schema": {"$ref": "other.yaml#/X"}}}})
    with pytest.raises(SpecError, match="bundle"):
        build_model(spec)
    spec = make_spec(requestBody={"content": {"application/json": {"schema": {"$ref": "#/components/nope"}}}})
    with pytest.raises(SpecError, match="does not resolve"):
        build_model(spec)


def test_ref_cycle_is_error() -> None:
    spec = make_spec(requestBody={"content": {"application/json": {"schema": {"$ref": "#/components/a"}}}})
    spec["components"] = {"a": {"$ref": "#/components/b"}, "b": {"$ref": "#/components/a"}}
    with pytest.raises(SpecError, match="cyclic"):
        findings(spec, spec)


def test_bom_and_crlf(tmp_path: Path) -> None:
    p = tmp_path / "s.yaml"
    p.write_bytes(b"\xef\xbb\xbf" + YAML_SPEC.replace("\n", "\r\n").encode("utf-8"))
    assert load_spec(p)["openapi"] == "3.0.3"


def test_json_keeps_script_path_unescaped() -> None:
    from contract_diff.diff import summarize
    from contract_diff.report.render import render_json

    old = make_spec()
    new = make_spec()
    new["paths"]["/a/<script>x</script>"] = {"get": {"responses": {"200": {"description": "ok"}}}}
    out = render_json(summarize(build_model(old), build_model(new), [], set()))
    assert "/a/<script>x</script>" in json.loads(out)["findings"][0]["operation"]
