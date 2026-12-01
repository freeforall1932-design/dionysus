# Bollinger Bands (`bb`)

**Tier:** 1 · **Category:** volatility · **Status:** draft · **Spec version:** 1 (2026-11-30)

## Inputs

| id | title | type | default | range |
|---|---|---|---|---|
| `length` | Length | integer | `20` | 1–500 |
| `mult` | Std dev multiplier | float | `2` | 0.1–10 |

## Outputs

| id | title | style | pane |
|---|---|---|---|
| `basis` | Basis | line | main |
| `upper` | Upper | band | main |
| `lower` | Lower | band | main |

## Warm-up

**Bars:** `19` — All three plots start together with the basis window.

**NaN policy:** `null-until-warm` · **Reset:** none

## Algorithm

1. basis = SMA(close, length).  
   *evidence:* `public-formula` — Bollinger
2. sd = population standard deviation of the same window (divide by n, not n-1).  
   *evidence:* `public-formula` — definition used by the reference product in our probes
3. upper = basis + mult*sd; lower = basis - mult*sd.  
   *evidence:* `public-formula`

## Evidence

- **book** — Bollinger, J., Bollinger on Bollinger Bands (2001)
- **fixture** — tests/indicators.test.js: bands are symmetric around the basis

## Open questions

- Population vs sample standard deviation is a CP-3 probe (they differ by sqrt(n/(n-1))).

## Conformance

`tests/indicators.test.js` asserts this spec's warm-up, seeds and range invariants. Numeric parity is CP-7/CP-8 and is **not claimed here**.
