# Exponential Moving Average (`ema`)

**Tier:** 1 · **Category:** trend · **Status:** draft · **Spec version:** 1 (2026-11-30)

## Inputs

| id | title | type | default | range |
|---|---|---|---|---|
| `length` | Length | integer | `20` | 1–500 |
| `source` | Source | enum | `close` | open, high, low, close, hl2, hlc3 |

## Outputs

| id | title | style | pane |
|---|---|---|---|
| `ema` | EMA | line | main |

## Warm-up

**Bars:** `19` — Seed at index length-1 with the SMA of the first `length` values.

**NaN policy:** `null-until-warm` · **Reset:** none

## Algorithm

1. alpha = 2 / (length + 1).  
   *evidence:* `public-formula` — standard EMA smoothing constant
2. Seed: ema[length-1] = SMA of values[0..length-1].  
   *evidence:* `public-formula` — common seeding convention
3. Recurse: ema[i] = alpha*value[i] + (1-alpha)*ema[i-1].  
   *evidence:* `public-formula`
4. Open question: seed with SMA vs first value. Both are in use; the difference decays geometrically and must be settled by probe.  
   *evidence:* `open-question`

## Evidence

- **public-doc** — Exponential smoothing ([link](https://en.wikipedia.org/wiki/Exponential_smoothing))
- **fixture** — tests/indicators.test.js asserts the seed and alpha

## Open questions

- EMA seed convention (SMA vs first value) is a CP-3 probe.

## Conformance

`tests/indicators.test.js` asserts this spec's warm-up, seeds and range invariants. Numeric parity is CP-7/CP-8 and is **not claimed here**.
