# Simple Moving Average (`sma`)

**Tier:** 1 · **Category:** trend · **Status:** draft · **Spec version:** 1 (2026-11-30)

## Inputs

| id | title | type | default | range |
|---|---|---|---|---|
| `length` | Length | integer | `20` | 1–500 |
| `source` | Source | enum | `close` | open, high, low, close, hl2, hlc3 |

## Outputs

| id | title | style | pane |
|---|---|---|---|
| `sma` | SMA | line | main |

## Warm-up

**Bars:** `19` — First value at index length-1; the window must be full.

**NaN policy:** `null-until-warm` · **Reset:** none

## Algorithm

1. Sum the last `n` values of the source series and divide by `n`.  
   *evidence:* `public-formula` — arithmetic mean
2. Emit null for indices 0..n-2; no partial windows.  
   *evidence:* `public-formula` — definition of a moving window
3. The window slides one bar at a time; values outside the window never contribute.  
   *evidence:* `public-formula`

## Evidence

- **public-doc** — Moving average, arithmetic mean of a window ([link](https://en.wikipedia.org/wiki/Moving_average))
- **fixture** — fixtures/synthetic-btc-like-1h.json (SMA(20) recomputed from its own bars)

## Open questions

- Whether the reference product counts the seed bar as index n-1 (it does in the probes we have) — needs CP-2.

## Conformance

`tests/indicators.test.js` asserts this spec's warm-up, seeds and range invariants. Numeric parity is CP-7/CP-8 and is **not claimed here**.
