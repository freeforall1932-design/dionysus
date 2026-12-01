# Supertrend (`supertrend`)

**Tier:** 2 · **Category:** trend / volatility · **Status:** draft · **Spec version:** 1 (2026-11-30)

## Inputs

| id | title | type | default | range |
|---|---|---|---|---|
| `length` | ATR Length | integer | `10` | 1–100 |
| `mult` | Multiplier | number | `3` | 0.1–20 |

## Outputs

| id | title | style | pane |
|---|---|---|---|
| `supertrend` | Supertrend | line | main |
| `direction` | Direction | line | separate |

## Warm-up

**Bars:** the ATR warm-up, `length − 1`. Nothing is drawn before the first ATR.

**NaN policy:** `null-until-warm` · **Reset:** none

## Algorithm

1. `atr` over `length` — see [`atr`](atr.md).  
   *evidence:* `public-formula`
2. mid = (high + low) / 2; upper = mid + mult × ATR; lower = mid − mult × ATR.
3. Ratchet: upper = min(upper, upper_prev) while the previous close ≤
   upper_prev; lower = max(lower, lower_prev) while the previous close ≥
   lower_prev. This is what makes the band one-sided.  
   *evidence:* `public-formula` — the widely published formulation
4. Flip: trend starts up. Close below the lower band flips it down; close above
   the upper band flips it up. `supertrend` is the band in the direction of the
   trend.  
   *evidence:* `dated-observation` — the published pseudocode differs between authors
   on whether the flip test uses the *current* band or the *ratcheted previous*
   one
5. `direction` is +1 / −1.

## Evidence

- **public doc** — the widely circulated Supertrend formulation (as used by
  several open-source charting projects), not any one vendor's code
- **fixture** — `tests/indicators.test.js`: band sits on the correct side of
  price for the signalled direction

## Open questions

**This is the study with the most divergent published variants.** All of the
following are in the wild, and they produce visibly different lines:

- flip test against the current band vs the previous band;
- whether the ratchet references the previous *close* or the previous
  *supertrend value*;
- whether the first bar is forced to an up-trend or seeded from close vs mid;
- ATR seeded by SMA (ours) vs first-true-range.

Ours follows the most common formulation and is internally consistent; it is
**not** verified against any product. `E-3` is what would settle it.

## Conformance

Invariants only. **Numeric parity is not claimed.**
