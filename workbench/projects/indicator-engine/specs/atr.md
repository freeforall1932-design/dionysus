# Average True Range (`atr`)

**Tier:** 1 · **Category:** volatility · **Status:** draft · **Spec version:** 1 (2026-11-30)

## Inputs

| id | title | type | default | range |
|---|---|---|---|---|
| `length` | Length | integer | `14` | 1–200 |

## Outputs

| id | title | style | pane |
|---|---|---|---|
| `atr` | ATR | line | separate |

## Warm-up

**Bars:** `13` — Seed at index length-1 over the first `length` true ranges.

**NaN policy:** `null-until-warm` · **Reset:** none

## Algorithm

1. TR[0] = high[0] - low[0]; TR[i] = max(high-low, |high-prevClose|, |low-prevClose|).  
   *evidence:* `public-formula` — Wilder
2. ATR = Wilder smoothing (alpha = 1/length) of TR, seeded with the SMA of the first `length` TRs.  
   *evidence:* `public-formula` — Wilder's RMA

## Evidence

- **book** — Wilder, J. W. (1978), Average True Range
- **fixture** — tests/indicators.test.js: TR first bar = high-low; ATR warm-up = length-1

## Open questions

- SMA-seeded vs first-value-seeded RMA is shared with EMA/RSI — one probe settles three.

## Conformance

`tests/indicators.test.js` asserts this spec's warm-up, seeds and range invariants. Numeric parity is CP-7/CP-8 and is **not claimed here**.
