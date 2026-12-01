# specs/ — one authoritative spec per indicator

A spec is the contract between the catalogue (what the UI shows), the fixtures
(what the numbers are) and the implementation (what the code does). It is written
so that someone with no access to this repository could reimplement the indicator
from the page alone.

## A spec must contain

1. **Inputs** — id, title, type, default, range. These become the settings dialog.
2. **Outputs** — id, title, style, pane, unit. These become the plotted series.
3. **Warm-up** — the exact bar count (or formula) before the first value, and the
   NaN policy (`null-until-warm`, `first-value-fills-warmup`, …).
4. **Algorithm** — ordered steps in plain math. Every step carries an evidence tag:
   `public-formula`, `dated-observation`, `fixture-match` or `open-question`.
5. **Edge cases** — seeding, zero-division, gaps, session reset. Cross-link
   [../docs/conventions.md](../docs/conventions.md).
6. **Evidence** — book/paper/public-doc/own-probe/fixture entries with dates.
7. **Open questions** — anything the spec does not settle. An empty list is a claim
   that the indicator is fully understood; be stingy with it.

## Machine mirror

The prose page is authoritative for humans; the sibling JSON (same slug) is the
mirror checked by `schemas/spec.schema.json` and consumed by tests. When they
disagree, the JSON is what the code follows and the page gets fixed.

## Status ladder

`draft` → `observed` (reproduces its probes) → `verified` (probes **and** edge
cases) → `shipped`. A spec that cannot be reproduced from allowed inputs is
`blocked`, stays out of the release, and keeps its open questions visible.

## What exists

**Tier 1** (`E-5`, CP-4): `sma` · `ema` · `rsi` · `macd` · `bb` · `atr` · `vwap`
**Tier 2**: `stoch` · `adx` · `supertrend` · `ichimoku`

Eleven indicators, each as a page plus a JSON mirror, all `status: draft`. Every
one lists its open convention questions — that list is the most useful part of
each spec, because it is the difference between "we implemented the published
formula" and "we match a product".

## What `draft` means here

The algorithm steps are written from public formulas and the implementation
follows them. **No spec is `observed` or `verified`**, because neither requires
anything less than reproducing an external probe, and no external probe exists
yet (`E-3`). The parity harness reports `scope: self-consistency` for the same
reason, and says so in its own output.

## Still planned

`adx`, `supertrend` and `ichimoku` have no fixtures — the published variants
differ enough (flip rules, displacement axis, RMA seeding) that a fixture built
from our own choices would encode those choices as if they were facts. Their
specs therefore carry the disagreement explicitly instead.
