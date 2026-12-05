# indicator-engine — TradingView-compatible indicator engine (clean-room)

**Status:** CP-0 complete (skeleton, schemas, plan, verification). Nothing is
reverse engineered yet. Next gate: CP-1 behavior catalog.

**What this is.** A pure, testable implementation of the Tier-1/Tier-2 trading
indicators (SMA, EMA, RSI, MACD, Bollinger Bands, ATR, VWAP, Stochastic, ADX,
Supertrend, Ichimoku) and the settings/plot contract around them, targeting
numeric parity with what TradingView renders on the same OHLCV input.

**How it gets there.** Public, published mathematical definitions (Wilder 1978,
Appel, Bollinger, Ichimoku Sanjin, the standard ADX/Supertrend formulations) plus
our **own** probes: values read off our own licensed account, our own browser
DevTools sessions, and public exchange data (Binance `kline` endpoints). The
engine is built from those, not from anyone's bundle.

**What this is not.** It does not redistribute TradingView code, minified
bundles, proprietary datasets, text, icons, layout assets, name or logo, and it
does not claim to be TradingView. See [constraints](docs/constraints.md) — this
is a deliberate, written boundary, not an accident, and the boundary is exactly
why the tier gates in [PLAN.md](PLAN.md) are *numeric parity*, not *copying*.

## Licence position

The only third-party component is TradingView's Apache-2.0 `lightweight-charts`
renderer, vendored with its licence. See
[THIRD-PARTY-NOTICE.md](THIRD-PARTY-NOTICE.md) for what is included and, more
usefully, what is not.

## Layout

| Path | What lives there |
|---|---|
| `docs/constraints.md` | The rulebook every later step obeys (scope, evidence, licensing, sign-off) |
| `docs/verification-2026-11-30.md` | The Windows-msix vs Linux-deb claim, checked against the artifacts |
| `docs/dispatch-2026-11-30.md` | Which requested CP-0 actions were executed, which were declined and why |
| `docs/catalog/` | CP-1 per-indicator UI/settings/plot catalog |
| `docs/conventions.md` | CP-3 edge-case conventions (seeding, warm-up, NaN) resolved from **observation**, not from decompiled source |
| `specs/` | CP-4 one authoritative spec per indicator |
| `schemas/` | Machine-checked JSON Schemas for probes, specs and parity reports |
| `src/bars.js` | The session/interval layer (`E-6`): buckets, tick→OHLCV, gap reporting, session specs and reset points. Pure functions, no DOM, no network |
| `src/indicators/` | Where CP-6's implementations are *moving to*; today the 20 studies live in `ui/src/indicators.js` (see `E-12`) |
| `tests/` | Synthetic-math unit tests plus spec-conformance tests |
| `fixtures/` | Committed probe values (our own data only — see constraints §4) |
| `parity/` | CP-7 harness and reports |
| `ui/` | The chart: zero-dep Node server, TradingView's Apache-2.0 `lightweight-charts` renderer, our layout, and a UDF data feed over public candles |
| `tools/` | Schema validator and fixture tooling (stdlib only) |

## Documents

- [PLAN.md](PLAN.md) — the 12 checkpoint gates
- [STATUS.md](STATUS.md) — where it stands today
- [SESSION_HANDOFF.md](SESSION_HANDOFF.md) — for the next session: decisions awaiting review, what is not done
- [BACKLOG.md](BACKLOG.md) — every unordered item with an ID and a status
- [docs/constraints.md](docs/constraints.md) — the rulebook
- [docs/conventions.md](docs/conventions.md) — the edge cases, each tagged by its evidence class
- [docs/sessions-2026-12-02.md](docs/sessions-2026-12-02.md) — the session layer: what it proves, and what it refuses to guess

## Run the gates

```sh
cd workbench/projects/indicator-engine
python3 tools/validate_schemas.py            # schemas are valid JSON Schema + the example probes validate
python3 tools/validate_schemas.py --selftest # proves the validator can fail
node --test tests/*.test.js                           # engine unit tests (node:test, no dependencies)
python3 tools/check_docs.py                  # PLAN/STATUS consistency
python3 tools/check_backlog.py               # BACKLOG/PLAN agreement
```

From the repository root, `python3 skills/validate_skills.py` must also stay
green (it checks the backticked paths in this project's markdown).

## The recipe

20 studies are implemented today: SMA, EMA, WMA, HMA, VWMA, Bollinger, Keltner,
Donchian, RSI, Stochastic, MACD, CCI, Williams %R, Momentum, ROC, ADX/DMI,
Supertrend, Ichimoku, ATR, VWAP — each with per-instance settings and a generated
dialog, plus horizontal-line and trendline drawing tools.

How the "TradingView feel" is assembled from open parts — which layer is their
Apache-2.0 renderer, which is their documented UDF protocol, and which is ours —
is written down in [docs/ui-recipe-2026-11-30.md](docs/ui-recipe-2026-11-30.md).

## Conventions

- No runtime dependencies. Node's `node:test` for tests, Python stdlib for tooling.
- Every indicator is a pure function `(bars: Bar[], settings) => Series`.
- Warm-up is `null`, never `0`, and never silently back-filled.
- A number in `fixtures/` must name where it came from (symbol, interval, source,
  capture time) and be re-derivable from the committed capture.
