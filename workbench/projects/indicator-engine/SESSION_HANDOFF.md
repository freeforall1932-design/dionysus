# SESSION_HANDOFF — indicator-engine

**Session date:** 2026-11-30 · **Branch:** `arena/fdb116c6-dionysus` ·
**PR:** [#8](https://github.com/freeforall1932-design/dionysus/pull/8) (open, CI green) ·
**Next checkpoint:** CP-1

This page is for whoever picks this up next — human or agent. It says what
happened, what is **written but not reviewed**, what is **not done**, and what to
do first. It is deliberately blunt.

---

## 1. What this session did

| # | Act | Result |
|---|---|---|
| 1 | Checked the Windows-MSIX-vs-Linux-deb claim | Mostly true, three points corrected once the artifacts arrived |
| 2 | CP-0 skeleton | `PLAN.md`, `STATUS.md`, three JSON Schemas, validator with a failing self-test, doc checker, one fixture, contract tests |
| 3 | Inspected the owner's Drive archive (`source.7z`, 263 MB → 843 MB) | MSIX + deb + expanded Android APK, **in `/tmp` only**; findings written, nothing committed |
| 4 | Architecture study | `docs/how-tradingview-works-2026-11-30.md` |
| 5 | The recipe | `docs/ui-recipe-2026-11-30.md` |
| 6 | Built the chart (`ui/`) | 20 studies, generated settings dialog, drawings, oscillator pane, UDF data feed |
| 7 | Merged `origin/dionysus` | Zero conflicts, 60 foreign-dub tests still pass |
| 8 | Opened PR #8 | Green, mergeable, awaiting your review |

## 2. Written but **not reviewed** by the owner

These are decisions I made on your behalf. They are the things to read first, and
each one can be overturned:

| # | Decision | Where | Why it needs you |
|---|---|---|---|
| **R-1** | Replacing the brief's "invert every constraint" rulebook with `constraints.md` | `docs/constraints.md` | You asked for inverted rules; I wrote the opposite and recorded why. If you disagree, say so and I will rewrite the gate, not the evidence |
| **R-2** | Evidence route = published maths + public candles + own probes; no decompiled code, no scraping, no asset copying | same | This is the plan's foundation. It cannot be changed quietly later |
| **R-3** | Synthetic-fallback data policy (committed deterministic fixture, `SYNTH` badge, "not a quote") | `ui/server.mjs`, `fixtures/synthetic-btc-like-1h.json` | If you would rather the preview show an error than fake bars, that is a one-line change — and arguably the more honest default for production |
| **R-4** | Path B rebuilt from scratch (dialog + drawings + 20 studies) instead of requesting Advanced Charts | `ui/src/settings.js`, `ui/src/drawings.js` | You chose this; confirm the *feature order* (templates vs Fibonacci) |
| **R-5** | Warm-up conventions: SMA seed for EMA/RMA, null-prefix, population stdev, cumulative VWAP | `docs/conventions.md` | Four are still `open-question`; they need probes (CP-2/CP-3) to become facts |
| **R-6** | CP-R marked done, CP-6/CP-9 marked `doing` without sign-off | `PLAN.md` | Ticked states are claims about progress. Audit them |
| **R-7** | PR #8 not merged | — | Deliberately left to you |

## 3. Not done (engineering)

Short form; the full list with IDs is [BACKLOG.md](BACKLOG.md).

- **CP-1** behaviour catalogue — no `docs/catalog/<indicator>.md` exists yet.
- **CP-2/CP-3** probes and edge-case probes — one synthetic fixture, nothing from
  a real session, no consented readings.
- **CP-4** specs — `specs/sma.md` was promised and never written; the fixture even
  points at it and the validator prints a note every run.
- **CP-7/CP-8** parity harness and parity pass — no report exists; **no indicator
  is "verified" against anything**.
- Chart: templates/persistence, Fibonacci/ray/rect/text/measure, chart-type
  switcher, compare overlay, live ticks.
- Engine: `bars`/session module (TV's own split), settings-dialog → spec wiring,
  ATR/ADX/Supertrend/Ichimoku have **no unit tests beyond invariants**.

## 4. What the next session should do first

1. Read `PLAN.md` §"What changed from the original brief" — it is the only place
   that explains the substitution, and skipping it makes everything else look odd.
2. Run the four gates; if any fails, fix that before adding features:
   ```sh
   cd workbench/projects/indicator-engine
   python3 tools/validate_schemas.py --selftest
   python3 tools/check_docs.py
   node --test tests/*.test.js          # 41 expected
   python3 ../../../skills/validate_skills.py
   ```
3. Take **one** of the owner's answers (symbol set, display precision, probe
   consent) and close CP-1 for a single indicator — SMA first, it is the cheapest
   and it is already implemented twice (fixture + registry).
4. Only then touch parity.

## 5. Evidence pointers (do not re-derive these)

| Claim | Evidence |
|---|---|
| Desktop is Electron 45.2.1 / Chrome 156, app 3.5.1 | `docs/artifact-inspection-2026-11-30.md` §2, read from the deb binary |
| MSIX ships a 9.0 MB source map; deb ships none | same §2a/§2b |
| Android chart is native Compose; HTML is reCAPTCHA only | same §3 |
| Desktop shell has **zero** indicator code | same §4 (`Wilder`, `rma(`, `Supertrend` … all 0 hits) |
| `studylib.sdk` is the bar/session layer, not indicators | `docs/how-tradingview-works-2026-11-30.md` §4 |
| Entitlements are data (`benefits.json`), free = 2 studies | same §5 |
| UDF endpoint contract | `docs/ui-recipe-2026-11-30.md` §4 + `ui/server.mjs` |

The artifacts themselves live in `/tmp/tv` and are **not** in the repo. If a later
session needs them, re-download from Drive; do not commit them.

## 6. Not verifiable in this environment

- The rendered page: Playwright's browser CDN is blocked, so no screenshot was
  taken. Server, assets, data, UDF responses and all 41 tests are verified.
- Live market data: every exchange host is blocked from this sandbox.
- CI beyond the run recorded in PR #8 (`46686491313`, pass).
- Anything about numeric parity with TradingView — that is CP-7's job and it has
  not started.


## Addendum — 2026-11-30, later in the same day

Landed since the handoff above was written:

| Item | State |
|---|---|
| `E-5` specs | **done** for 11 indicators (Tier 1 + `stoch`/`adx`/`supertrend`/`ichimoku`) |
| `E-8` parity harness | **done**; reports `scope: self-consistency`, `external_probes: 0` |
| `U-6`/`U-7` presets + persistence | **on-ui**, wired through `chart.js`, covered by tests |
| `U-8`/`U-16`/`U-17` Fibonacci + text | **done** |
| `U-9` ray/rect/measure | **done** |
| `U-10` chart types | **on-ui** (candles, hollow, bars, line; area remains) |
| `U-18` headless UI test | **done** — `workbench/projects/indicator-engine/tools/smoke-ui.mjs`, in CI, found 2 real defects |
| `P-5`/`P-6` notice + our own CI | **done** — `.github/workflows/indicator-engine.yml` at the repo root |

**The next session should start with `E-3`, not with more features.** Everything
above is unverified against any external reference, and adding a twelfth study
before the first probe exists increases the amount of unverified code. One
consented reading of SMA/RSI values from a real chart would flip the parity
report from `self-consistency` to `parity` and change what every other document
can claim.

Second priority: `E-6` (session/gap handling) — VWAP cannot be finished without
a session definition, and the daily-reset question blocks `D-1`.

Third: `U-15` — nobody has looked at the rendered UI. A screenshot of the dialog
and the drawing layer would be the cheapest quality signal available.

---

## Addendum — 2026-12-02: merged, reconciled, and E-6 landed

Everything above was written when PR #8 was open. It is kept as written, because
a handoff that quietly rewrites itself is worthless. What changed since:

| Item | State |
|---|---|
| PR #8 (this project) | **merged** 2026-12-01 as `d87c77e`; the branch it names no longer exists |
| PR #9 (the two October branches) | **merged** 2026-12-02 as `e0a9a76` — `opera-sync-export` and `binance-intel` now sit next to this project on the tip |
| `E-6` session/`bars` module | **done** — [`src/bars.js`](src/bars.js), 32 tests, [write-up](docs/sessions-2026-12-02.md) |
| `docs/conventions.md` §4 | "VWAP reset boundary" **closed** (public-formula + tests). Typical price and zero-volume stay `open-question` |
| Tracking docs | reconciled: `P-3` was claiming a merged PR was `review`, `E-1` claimed 41 tests (91 before this session, 123 after), `U-10` said `none` for four shipped chart types |
| Test count | **123**, from 91 |

The ordering advice in the addendum above still holds, minus one item:

1. **`E-3` is still first.** Nothing here is verified against anything external,
   and the session layer does not change that — it decides *where a reset is*, not
   whether a real chart resets there. A session spec is now a parameter you can
   answer in one line (`{ continuous: true }` for crypto spot, an exchange window
   for equities), which is what `E-6` bought.
2. ~~`E-6`~~ — done. Its consumer is now a small step: give VWAP a session spec and
   reset at `sessionResetIndex` rather than a second study, and answer `D-1`'s
   daily-reset question the same way.
3. `E-12` (new) — the 20 studies still live in `ui/src/indicators.js` while
   `package.json` exports `src/index.js`. Extracting them is mechanical and
   deliberately not bundled into `E-6`, because a refactor and a new module in one
   diff hides both.
4. `U-15` is unchanged: the chart's *content* is pixel-gated; the HTML/CSS chrome
   around it has still never been seen by a human.
