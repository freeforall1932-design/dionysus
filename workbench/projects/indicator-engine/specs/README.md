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

## Tier 1 files — **planned, none written yet** (CP-4)

Status: `planned`. The list below is the target, not the current tree; `specs/`
contains this README and nothing else until CP-4.

`sma.md` · `ema.md` · `rsi.md` · `macd.md` · `bb.md` · `atr.md` · `vwap.md`

Tier 2 (after CP-8): `stoch.md` · `adx.md` · `supertrend.md` · `ichimoku.md`

`fixtures/example-sma-synthetic.json` and `fixtures/synthetic-btc-like-1h.json`
already point at `specs/sma.md`; that file lands in CP-4, and `workbench/projects/indicator-engine/tools/validate_schemas.py`
prints a note about it on every run until then (deliberately visible, not silenced).
