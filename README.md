# contract-diff

Detect breaking changes between two OpenAPI specs: per-location findings with rule ids and severities, required semver bump, CI gates, baselines and shareable reports.

![CI](https://github.com/kevin-vasilescu/contract-diff/actions/workflows/ci.yml/badge.svg)
![License: MIT](https://img.shields.io/badge/license-MIT-blue.svg)
![Python 3.11+](https://img.shields.io/badge/python-3.11%2B-blue.svg)

> **Responsible use.** Findings are review prompts derived from a documented rule table, not proof that clients will or will not break. The tool compares contracts, not behavior. Severities encode common conventions that your consumers may weigh differently, so use `--ignore` and `--baseline` deliberately. The tool never touches the network. It parses spec files defensively, but treat specs from unknown sources with care. The sample API is fictional.

## Why this exists

Breaking API changes are usually found by consumers. The same schema edit can be safe in a request and breaking in a response (adding an enum value is harmless in a request, but a client reading a response may not expect it). contract-diff applies that direction rule explicitly and tells you which rule fired and where.

## Install

```bash
pip install git+https://github.com/kevin-vasilescu/contract-diff.git
```

Python 3.11+. The only runtime dependency is PyYAML.

## Quickstart

```bash
contractdiff sample --out ./tmp
contractdiff diff ./tmp/pets/old.json ./tmp/pets/new.json
contractdiff bump ./tmp/pets/old.json ./tmp/pets/new.json
contractdiff ops ./tmp/pets/old.json
```

Output of `diff` on the bundled pets pair (captured from a real run):

```text
13 changes: 6 breaking, 3 warnings, 4 info. 3 of 4 operations have breaking changes. Required version bump: major; 1.2.0 -> 1.3.0 is insufficient.

BREAKING (6)
  PARAM_ADDED_REQUIRED GET /pets - parameter query owner [owner]
  PARAM_TYPE_CHANGED GET /pets - parameter query limit [integer->string]
  REQ_ENUM_VALUE_REMOVED POST /pets - requestBody application/json $.status [pending]
  REQ_RANGE_TIGHTENED POST /pets - requestBody application/json $.name [maxLength]
  SECURITY_ADDED POST /pets - security
  OP_REMOVED DELETE /pets/{petId} - operation

WARNING (3)
  RESP_ENUM_VALUE_ADDED GET /pets - response 200 application/json $[].status [archived]
  RESP_ENUM_VALUE_ADDED POST /pets - response 201 application/json $.status [archived]
  RESP_ENUM_VALUE_ADDED GET /pets/{id} - response 200 application/json $.status [archived]

INFO (4)
  OP_DEPRECATED GET /pets - operation
  REQ_PROP_ADDED_OPTIONAL POST /pets - requestBody application/json $.tag [tag]
  PATH_PARAM_RENAMED GET /pets/{id} - parameter path position 1 [petId->id]
  RESP_STATUS_REMOVED GET /pets/{id} - response 404 [404]

Ignored: 0. Baselined: 0.
```

`bump`:

```text
Required bump: major
Actual bump: minor
Status: INSUFFICIENT
```

## How to read a finding

A finding has a rule id, a severity (`breaking`, `warning`, `info`), an operation, a location and a key. Schema findings use a `REQ_` prefix when the schema is on the request side and `RESP_` on the response side.

| Change | Request side | Response side |
| --- | --- | --- |
| Enum value added | info | warning |
| Enum value removed | breaking | info |
| Property added (required) | breaking | info |
| Property removed | warning | breaking |
| Range tightened | breaking | info |
| Nullable added | info | breaking |

The full table (60 rules) is printed by `contractdiff rules` and lives in `src/contract_diff/data/rules.csv`.

## CLI

| Command | Purpose |
| --- | --- |
| `diff OLD NEW` | Compare two specs. Options: `--fail-on breaking`, `warning` or `none`; `--ignore RULE`; `--baseline FILE`; `--format text`, `md`, `json`, `csv` or `github`; `--out PATH`; `--out-dir DIR --formats md,json,csv`; `--name NAME` |
| `ops SPEC` | List operations (`--format text`, `csv` or `json`) |
| `bump OLD NEW` | Required versus actual semver bump |
| `baseline OLD NEW --out FILE` | Write a baseline of current fingerprints |
| `validate SPEC...` | Load and normalize files, print problems |
| `sample --out DIR` | Write the bundled sample pair |
| `rules` | Print the rule table (`--format text`, `md` or `csv`) |

Exit codes: `0` success, `1` data or validation error, `2` usage error, `3` gate failed (`--fail-on`).

## CI usage

```yaml
- uses: actions/checkout@v7
  with:
    fetch-depth: 0
- name: Compare spec with base branch
  run: |
    pip install git+https://github.com/kevin-vasilescu/contract-diff.git
    git show origin/${{ github.base_ref }}:openapi.yaml > /tmp/old.yaml
    contractdiff diff /tmp/old.yaml openapi.yaml --format github --fail-on breaking
```

The `github` format prints one workflow command per finding, so findings show up as annotations. A composite `action.yml` is included in the repo root but has not been exercised in CI yet.

## Adopting on a legacy API

```bash
contractdiff baseline old.yaml new.yaml --out contractdiff.baseline.json
contractdiff diff old.yaml new.yaml --baseline contractdiff.baseline.json --fail-on breaking
```

Findings listed in the baseline are dropped (counted as `baselined`), so only new problems fail the gate.

## Python API

```python
from contract_diff.diff import run_diff

result = run_diff("old.json", "new.json", ignore=["OP_DEPRECATED"])
print(result.headline)
for finding in result.findings:
    print(finding.severity, finding.rule, finding.location)
```

## Repository map

- `src/contract_diff/` the package (loader, refs, normalize, schemas, diff, rules, semver, baseline, report, cli)
- `src/contract_diff/data/` the rule table and the bundled sample pair
- `tests/` pytest suite with hand-derived expectations and the pets fixtures
- `docs/` design decisions

## Limitations

- It compares contracts, not behavior.
- Response headers, links, callbacks, webhooks, servers, `additionalProperties`, `exclusiveMinimum`/`exclusiveMaximum`, `format`, `pattern`, discriminators and security scopes are ignored.
- Only local `$ref`s work; bundle multi-file specs first.
- oneOf/anyOf variants are matched by exact content, so a modified variant shows as removed plus added.
- allOf merging is shallow.
- Shared schemas are reported once per use.
- Not implemented in this version: HTML reports, per-operation pages, SVG charts, extra sample APIs, a reference differ and property-based tests (see `docs/decisions.md`).

## Roadmap

SARIF output, external `$ref` bundling, response header checks, an `--old-ref git:REF:PATH` shortcut, per-consumer severity profiles.

## Privacy and safety

No network access, no telemetry. Loading enforces a 5 MB size cap and a 2,000,000 node cap (this also stops YAML alias bombs), and uses `yaml.safe_load` only.

## License

MIT, see [LICENSE](LICENSE).
