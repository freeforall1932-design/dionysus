# Volume Weighted Average Price (`vwap`)

**Tier:** 1 · **Category:** volume · **Status:** draft · **Spec version:** 1 (2026-11-30)

## Inputs

| id | title | type | default | range |
|---|---|---|---|---|
| `source` | Typical price | enum | `hlc3` | hlc3, hlcc4 |

## Outputs

| id | title | style | pane |
|---|---|---|---|
| `vwap` | VWAP | line | main |

## Warm-up

**Bars:** `0` — Exists from the first bar; the running sums start there.

**NaN policy:** `null-until-warm` · **Reset:** session (see conventions §4)

## Algorithm

1. typical = (high+low+close)/3 for hlc3, or (high+low+2*close)/4 for hlcc4.  
   *evidence:* `open-question` — both are published variants
2. pv += typical*volume; vol += volume.  
   *evidence:* `public-formula` — cumulative weighted mean
3. vwap[i] = pv/vol; if vol == 0 emit null rather than dividing.  
   *evidence:* `public-formula` — zero-volume guard
4. Reset pv/vol at the session boundary. For continuous crypto spot there is no reset in practice.  
   *evidence:* `open-question` — session definition is a bar-layer concern

## Evidence

- **public-doc** — VWAP definition ([link](https://en.wikipedia.org/wiki/Volume-weighted_average_price))
- **observation** — Reference product resets VWAP per session on equity symbols

## Open questions

- Typical price variant (hlc3 vs hlcc4) must be settled by probe.
- Session boundary for equity symbols depends on the target market.

## Conformance

`tests/indicators.test.js` asserts this spec's warm-up, seeds and range invariants. Numeric parity is CP-7/CP-8 and is **not claimed here**.
