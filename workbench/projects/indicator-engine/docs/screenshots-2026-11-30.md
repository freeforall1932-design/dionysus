# The pixel regression gate

| Doc | Question it answers |
|---|---|
| [render-screenshot-2026-11-30.md](render-screenshot-2026-11-30.md) | **How** a PNG is made without a browser (jsdom + Skia + resvg) |
| This file | **Does the picture still match?** |

`render-screenshot.mjs --check` is structural: it fails if the price pane is
blank or a requested drawing inked nothing. That catches "it broke completely".
It does not catch "it moved 40 pixels to the left" or "the up colour drifted".

`workbench/projects/indicator-engine/tools/visual-regression.mjs` is the regression half. Five scenes, rendered by
the same tool, compared against committed goldens:

| Scene | Flags |
|---|---|
| `candles-ema-rsi` | `--type candles` |
| `line` · `bars` · `hollow` | `--type line` / `bars` / `hollow` |
| `drawings-fib-trend-measure` | `--type candles --draw fib,trend,measure` |

```
npm run visual          # compare against docs/screenshots/golden/
npm run visual:update   # rewrite the goldens — look at the diff before committing
```

## Why it is not byte equality

Antialiasing can move a pixel by a step between machines. A pixel counts as
changed only when a channel moves by more than **12**, and the run fails when
more than **0.2%** of pixels changed. A colour or layout regression moves
thousands of pixels; a rounding difference moves a handful.

## Evidence the budget is honest

| Run | Result |
|---|---|
| Two consecutive runs, unchanged code | **0 / 504,000 px changed** — deterministic |
| Candle colours changed `#26a69a/#ef5350` → `#3fb950/#d29922` | **7.065% changed**, all five scenes **FAIL** |
| GitHub runner, same commit, `npm ci` | **drift** — advisory warning, not a hard failure (see above) |
| Colours reverted | 0 px changed, **VISUAL PASS** |

Transcript: [visual-proof-2026-11-30.txt](visual-proof-2026-11-30.txt).

## Where it runs, and how hard it gates

| Environment | Behaviour |
|---|---|
| Local / `npm run check` | **blocking** — 0 px drift on the reference machine |
| CI (`ubuntu-24.04`) | **advisory** — drift is a workflow warning plus a `pixel-drift` artifact; `render-screenshot.mjs --check` still gates hard |

That difference is deliberate and it is a limitation, not a design choice I like.
Goldens rendered in this sandbox did not reproduce on the GitHub runner —
15/15
pixel comparisons passed locally from a clean `npm ci`, so the cause is
environmental (rasteriser build, font stack, or both), not a code difference.
Rather than either (a) pretending the gate is portable, or (b) deleting it, the
CI step reports drift and keeps the images. To make it blocking in CI, run
`npm run visual:update` **on that runner** and commit the result — a separate
decision, because it would then drift on developer machines instead.

## What this still does not cover

- **The HTML/CSS chrome.** Toolbar, legend, chips, status line are HTML styled by
  `style.css`. jsdom computes no layout, so a CSS regression is invisible here.
  That half of `U-15` is still blocked on a machine with a real browser.
- Chrome's font rasterisation and letter spacing.
- Anything interactive: hover, drag, pinch, keyboard.

So `U-15` is *partial*, not *done*, and `P-7` is done for the rendered chart.
