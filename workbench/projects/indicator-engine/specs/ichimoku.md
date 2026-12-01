# Ichimoku Cloud (`ichimoku`)

**Tier:** 2 · **Category:** trend · **Status:** draft · **Spec version:** 1 (2026-11-30)

## Inputs

| id | title | type | default | range |
|---|---|---|---|---|
| `conversion` | Conversion (Tenkan) | integer | `9` | 1–100 |
| `base` | Base (Kijun) | integer | `26` | 1–100 |
| `spanB` | Span B | integer | `52` | 1–200 |
| `displacement` | Displacement | integer | `26` | 0–100 |

## Outputs

| id | title | style | pane |
|---|---|---|---|
| `tenkan` | Tenkan-sen | line | main |
| `kijun` | Kijun-sen | line | main |
| `spanA` | Senkou A | line | main |
| `spanB` | Senkou B | line | main |
| `chikou` | Chikou | line | main |

## Warm-up

**Bars:** `spanB − 1` before any line exists; the cloud also needs
`displacement` bars of future space.

**NaN policy:** `null-until-warm` · **Reset:** none — Ichimoku is deliberately
continuous across sessions.

## Algorithm

1. mid(n)[i] = (highest high + lowest low over the last n bars) / 2.  
   *evidence:* `public-formula` — Ichimoku Sanjin
2. tenkan = mid(conversion); kijun = mid(base).
3. spanA = (tenkan + kijun) / 2, plotted `displacement` bars **ahead**.
4. spanB = mid(spanB), plotted `displacement` bars ahead.  
   *evidence:* `public-formula`
5. chikou = close, plotted `displacement` bars **behind**.

## Evidence

- **book** — Goichi Hosoda, Ichimoku Kinko Hyo (as published)
- **fixture** — `tests/indicators.test.js`: the four lines exist after warm-up;
  tenkan responds faster than kijun

## Open questions

- **The displacement axis is the real difference between implementations.** We
  shift spanA/spanB forward and chikou back. A charting library that draws them
  un-shifted produces the same numbers against different bar indices — a test
  comparing arrays positionally will disagree even when both are "correct".
  Any parity fixture for Ichimoku must state which convention its times use.
- Does the product clamp spanA/spanB at the right edge, or leave the future
  area empty?
- Chikou is usually drawn as a line without a marker; some products hide it by
  default.

## Conformance

Invariants only. **Numeric parity is not claimed.**
