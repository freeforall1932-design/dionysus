# Moving Average Convergence Divergence (`macd`)

**Tier:** 1 · **Category:** momentum · **Status:** draft · **Spec version:** 1 (2026-11-30)

## Inputs

| id | title | type | default | range |
|---|---|---|---|---|
| `fast` | Fast length | integer | `12` | 1–200 |
| `slow` | Slow length | integer | `26` | 2–400 |
| `signal` | Signal length | integer | `9` | 1–100 |

## Outputs

| id | title | style | pane |
|---|---|---|---|
| `macd` | MACD | line | separate |
| `signal` | Signal | line | separate |
| `hist` | Histogram | histogram | separate |

## Warm-up

**Bars:** `slow-1 + signal-1` — MACD line at slow-1; signal and histogram a further signal-1 bars later (chain warm-up, not the maximum).

**NaN policy:** `null-until-warm` · **Reset:** none

## Algorithm

1. macdLine[i] = EMA(close, fast)[i] - EMA(close, slow)[i].  
   *evidence:* `public-formula` — Appel
2. signal[i] = Wilder-smoothed macdLine, seeded from the first non-null macdLine value.  
   *evidence:* `public-formula` — signal line
3. hist[i] = macdLine[i] - signal[i].  
   *evidence:* `public-formula`
4. Signal smoothing starts where the MACD line starts, so the signal warms up later than the MACD line.  
   *evidence:* `public-formula` — chain warm-up

## Evidence

- **public-doc** — MACD, Gerald Appel ([link](https://en.wikipedia.org/wiki/MACD))
- **fixture** — tests/indicators.test.js: macd@25 signal@33 hist@33 for 12/26/9

## Open questions

- Signal line smoothing: EMA(9) or RMA(9)? Both appear in the wild; CP-2 decides.

## Conformance

`tests/indicators.test.js` asserts this spec's warm-up, seeds and range invariants. Numeric parity is CP-7/CP-8 and is **not claimed here**.
