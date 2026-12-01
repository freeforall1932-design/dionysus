# Average Directional Index (`adx`)

**Tier:** 2 · **Category:** trend strength · **Status:** draft · **Spec version:** 1 (2026-11-30)

## Inputs

| id | title | type | default | range |
|---|---|---|---|---|
| `length` | DI Length | integer | `14` | 2–100 |
| `smoothing` | ADX Smoothing | integer | `14` | 2–100 |

## Outputs

| id | title | style | pane |
|---|---|---|---|
| `adx` | ADX | line | separate |
| `plusDI` | +DI | line | separate |
| `minusDI` | −DI | line | separate |

## Warm-up

**Bars:** `2 × smoothing + length − 2` by the strict definition. +DI/−DI become
available once `length` smoothed true ranges exist; ADX needs `smoothing` further
DM values after that. Our engine emits `null` until each series is genuinely
seeded — it does not backfill.

**NaN policy:** `null-until-warm` · **Reset:** none

## Algorithm

1. +DM[i] = high[i] − high[i−1] when that is positive and exceeds the drop,
   else 0; −DM is the mirror image on lows.  
   *evidence:* `public-formula` — Wilder
2. TR as in [`atr`](atr.md). Smooth +DM, −DM and TR with Wilder's RMA over
   `length`.  
   *evidence:* `public-formula` — Wilder's RMA
3. +DI = 100 × smoothed(+DM) / smoothed(TR); −DI likewise. Where smoothed TR is
   0 both DIs are `null`, not 0.  
   *evidence:* `dated-observation` — 0/0 is undefined; choosing 0 would fabricate a
   value
4. DX = 100 × |+DI − −DI| / (+DI + −DI); 0 when the sum is 0.
5. ADX = RMA(DX, `smoothing`), seeded from the first `smoothing` DX values.  
   *evidence:* `public-formula`

## Evidence

- **book** — Wilder, J. W. (1978), *New Concepts in Technical Trading Systems*
- **fixture** — `tests/indicators.test.js`: DI ≥ 0, ADX within 0–100

## Open questions

- Does the product's ADX use `length` for the DX smoothing too when `smoothing`
  is left at its default? Ours tracks two separate inputs; a probe with
  `length ≠ smoothing` settles it.
- The very first DX value depends on where the RMA seed starts. Adler-32 of the
  two conventions differs only in the first few bars — a 5-bar probe is enough,
  but it has not been made.
- Whether the first bar contributes a DM at all (no previous bar) is a
  one-index off-by-one that shifts the entire curve.

## Conformance

`tests/indicators.test.js` asserts invariants only. **Numeric parity is not
claimed.** `parity/run.mjs` has no ADX fixture yet because I cannot produce
external values for it here.
