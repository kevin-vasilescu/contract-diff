"""Shared helpers."""

from __future__ import annotations

import copy
from pathlib import Path
from typing import Any

from contract_diff.diff import diff_models, summarize
from contract_diff.normalize import build_model

FIX = Path(__file__).parent / "fixtures"
PETS_OLD = FIX / "pets" / "old.json"
PETS_NEW = FIX / "pets" / "new.json"


def make_spec(**op: Any) -> dict[str, Any]:
    """Build a one-operation spec; keyword arguments extend the GET /x operation."""
    operation: dict[str, Any] = {"responses": {"200": {"description": "ok"}}}
    operation.update(op)
    return {
        "openapi": "3.0.3",
        "info": {"title": "T", "version": "1.0.0"},
        "paths": {"/x": {"get": operation}},
    }


def body(schema: dict[str, Any], required: bool = True) -> dict[str, Any]:
    """Return a request body definition with one JSON schema."""
    return {"required": required, "content": {"application/json": {"schema": schema}}}


def resp(schema: dict[str, Any]) -> dict[str, Any]:
    """Return a responses object with one 200 JSON schema."""
    return {"200": {"description": "ok", "content": {"application/json": {"schema": schema}}}}


def findings(old: dict[str, Any], new: dict[str, Any]) -> list[tuple[str, str, str, str]]:
    """Return (rule, severity, location, key) tuples for two spec dicts."""
    out = diff_models(build_model(copy.deepcopy(old)), build_model(copy.deepcopy(new)))
    return [(f.rule, f.severity, f.location, f.key) for f in out]


def result(old: dict[str, Any], new: dict[str, Any]) -> Any:
    """Run the summary on two spec dicts."""
    return summarize(build_model(old), build_model(new), [], set())
