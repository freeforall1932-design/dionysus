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
Goldens rendered in this sandbox do not reproduce on the GitHub runner. Five
things were ruled out here before settling on "environmental":

| Checked | Result |
|---|---|
| Nondeterminism in the renderer | none found — no `Math.random`, no wall-clock in output; rAF is a fixed 8 ms timer |
| Local repeatability | 3 runs, identical SHA-256; also identical under a different `TZ` and `LANG` |
| Font fallback | the three known families (`sans-serif`, `DejaVu Sans`, `system-ui`) rasterise identically here |
| Dependency resolution | pinned with `npm ci` from the committed lockfile |
| Code difference | none — same commit is compared against itself |

What was **not** ruled out, because this sandbox cannot download runner artifacts
or logs (both redirect to a host it cannot reach): a different `@napi-rs/canvas`
or resvg binary in CI's install, a different font set on the runner image, or Skia
behaviour tied to the runner's CPU.

Rather than (a) pretending the gate is portable, (b) deleting it, or (c) rewriting
the goldens here until they coincidentally match, the CI step reports drift and
uploads the images. To make it blocking, run the workflow manually with
`update_goldens=true`, download the `goldens-regenerated` artifact, and commit it
— the reference then belongs to the machine that checks it. That is the honest
next step, and it needs someone who can download CI artifacts.

## What this still does not cover

- **The HTML/CSS chrome.** Toolbar, legend, chips, status line are HTML styled by
  `style.css`. jsdom computes no layout, so a CSS regression is invisible here.
  That half of `U-15` is still blocked on a machine with a real browser.
- Chrome's font rasterisation and letter spacing.
- Anything interactive: hover, drag, pinch, keyboard.

So `U-15` is *partial*, not *done*, and `P-7` is done for the rendered chart.
