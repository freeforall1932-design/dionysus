# Stochastic Oscillator (`stoch`)

**Tier:** 2 · **Category:** momentum · **Status:** draft · **Spec version:** 1 (2026-11-30)

## Inputs

| id | title | type | default | range |
|---|---|---|---|---|
| `length` | %K Length | integer | `14` | 1–100 |
| `smoothK` | %K Smoothing | integer | `1` | 1–20 |
| `smoothD` | %D Smoothing | integer | `3` | 1–20 |

## Outputs

| id | title | style | pane |
|---|---|---|---|
| `k` | %K | line | separate |
| `d` | %D | line | separate |

## Warm-up

**Bars:** `length − 1 + smoothK − 1 + smoothD − 1`. **Both outputs are null until
their own seed exists** — %K can be live while %D is still null.

**NaN policy:** `null-until-warm` · **Reset:** none

## Algorithm

1. rawK[i] = 100 × (close − lowest low over `length`) / (highest high − lowest
   low over `length`). When the range is 0, rawK = 50 — a flat window carries no
   directional information, and 50 is the neutral point.  
   *evidence:* `dated-observation` — the formula is public; the flat-window convention
   is a choice, and implementations differ (some emit 0, some 100, some null)
2. %K = SMA(rawK, smoothK); %D = SMA(%K, smoothD).  
   *evidence:* `public-formula` — Lane
3. Smoothing averages are taken over non-null values only, so a slow seed does
   not poison later bars.  
   *evidence:* `dated-observation` — this was a real bug here: the SMA ran over an
   array containing nulls and produced values before warm-up

## Evidence

- **book** — George Lane, Stochastic Oscillator
- **fixture** — `fixtures/stoch-14-1-3-synthetic.json`, cross-checked against an
  independent implementation

## Open questions

- Fast vs slow vs full stochastic: the defaults here are 14/1/3 (fast %K,
  smoothed %D). Some products default to 14/3/3.
- The flat-window value (50 vs 0 vs null) is unprobed.

## Conformance

**Cross-implementation parity only** — `parity/run.mjs` reports
`scope: self-consistency`. See `parity/README.md`.
