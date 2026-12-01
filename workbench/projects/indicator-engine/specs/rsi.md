# Relative Strength Index (`rsi`)

**Tier:** 1 · **Category:** momentum · **Status:** draft · **Spec version:** 1 (2026-11-30)

## Inputs

| id | title | type | default | range |
|---|---|---|---|---|
| `length` | Length | integer | `14` | 1–200 |
| `source` | Source | enum | `close` | open, high, low, close |

## Outputs

| id | title | style | pane |
|---|---|---|---|
| `rsi` | RSI | line | separate |

## Warm-up

**Bars:** `14` — Needs `length` bar-to-bar changes, so the first value is at index `length`.

**NaN policy:** `null-until-warm` · **Reset:** none

## Algorithm

1. change[i] = source[i] - source[i-1]; gain[i] = max(change,0); loss[i] = max(-change,0).  
   *evidence:* `public-formula` — Wilder 1978
2. Average gains and losses with Wilder's smoothing (alpha = 1/length), seeded by the SMA of the first `length` gains/losses.  
   *evidence:* `public-formula` — Wilder's RMA
3. RS = avgGain / avgLoss; RSI = 100 - 100/(1+RS).  
   *evidence:* `public-formula`
4. If avgLoss == 0 the RSI is 100 (no division by zero).  
   *evidence:* `public-formula` — limit case

## Evidence

- **book** — Wilder, J. W., New Concepts in Technical Trading Systems (1978)
- **fixture** — tests/indicators.test.js: monotonic rise pins RSI at 100, flat series does not divide by zero

## Open questions

- Whether the reference product starts RSI at index `length` or `length-1` is a CP-2 probe.

## Conformance

`tests/indicators.test.js` asserts this spec's warm-up, seeds and range invariants. Numeric parity is CP-7/CP-8 and is **not claimed here**.
