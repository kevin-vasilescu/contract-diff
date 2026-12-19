# Decisions

## Scope of v0.1.0
- Context: the full brief asks for about 200 files, HTML/SVG reports and five sample APIs.
- Decision: ship the P0 core (loading, refs, normalization, diff, rule table, semver, baseline/ignore, CLI, text/Markdown/JSON/CSV/GitHub reports, changelog, tests, CI) first.
- Consequence: HTML reports, per-operation pages, SVG charts, extra sample APIs, the reference differ and Hypothesis tests are not implemented yet.

## allOf merge order
- Context: the brief says properties are unioned with later entries winning and other keywords first-wins.
- Decision: the schema's own keywords come first, then allOf members in order.
- Consequence: for other keywords the schema's own value wins over allOf members.

## Unresolvable path parameters
- Context: a path parameter may name a segment not present in the template.
- Decision: such a parameter is keyed by name and reported as `parameter path <name>`.

## Media-type and status findings
- Decision: media-type findings use the location `requestBody` or `response <status>` with the media type as key.

## Operation id findings
- Decision: `OPERATION_ID_CHANGED` uses the key `old->new`.
