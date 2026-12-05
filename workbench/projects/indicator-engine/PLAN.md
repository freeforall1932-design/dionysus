# PLAN — indicator-engine

**Status:** CP-0, CP-4, CP-7 harness complete; CP-5's `bars`/session module landed (`E-6`) · **Next:** CP-1 · **Handoff:** [SESSION_HANDOFF.md](SESSION_HANDOFF.md) · **Worklist:** [BACKLOG.md](BACKLOG.md)

> CP-6 and CP-9 are `doing` on purpose: five indicators are implemented and a
> chart runs (`ui/`), but neither is signed off — that needs CP-7/CP-8 and the
> owner's CP-1 catalogue. · **Date checked:** 2026-11-30
**Rulebook:** [docs/constraints.md](docs/constraints.md) — if a step below conflicts
with it, the rulebook wins. **Architecture reference:**
[docs/how-tradingview-works-2026-11-30.md](docs/how-tradingview-works-2026-11-30.md).

Checkpoint states are `todo`, `doing`, `done`, `blocked` or `human` (human = needs
the owner's sign-off before the box can be ticked). `workbench/projects/indicator-engine/tools/check_docs.py` enforces
the shape of this table.

| CP | Checkpoint | Owner | Depends on | State | Gate (pass = next CP may start) |
|---|---|---|---|---|---|
| CP-0 | Repo & contracts bootstrap | Agent | — | done | Skeleton + 3 schemas + validator selftest + PLAN/STATUS committed; `validate_schemas.py --selftest` and `check_docs.py` exit 0 |
| CP-1 | Behavior catalog | Human + Agent | CP-0 | todo | Every Tier-1 indicator has `docs/catalog/<indicator>.md` with inputs, defaults, plots, pane, precision, warm-up seen in **our own** session; owner signs the set off |
| CP-2 | Value probes (fixtures) | Human + Agent | CP-1 | todo | ≥5 probes per Tier-1 indicator, each with candles from a public feed, capture time, source kind, and a re-derivation command; own-session readings carry owner consent |
| CP-3 | Edge-case probes | Human + Agent | CP-2 | todo | `docs/conventions.md` answers seeding, warm-up, NaN policy, gap handling and session reset for every primitive, each answer marked `public-formula` or `dated-observation` |
| CP-4 | Spec files | Agent | CP-3 | todo | One `specs/<indicator>.md` + machine mirror per Tier-1 indicator; steps cite public math, open questions listed, `spec.schema.json` validates |
| CP-5 | Core engine + settings schema | Agent | CP-4 | doing | Primitives (`sma`, `ema`, `rma`, `stdev`, `tr`, `cum`) **and a `bars`/session module** (TV keeps session+interval building separate from studies — see the architecture page) as pure functions; synthetic tests pass; settings-dialog generator builds controls from a spec. **Now:** `src/bars.js` + 32 tests (E-6), primitives and the settings generator exist — but the primitives still live in `ui/src/indicators.js`, so the package surface is not yet the engine (E-12) |
| CP-6 | Indicator implementations | Agent | CP-5 | doing | Tier-1 then Tier-2 indicators implemented against their specs; unit tests green per indicator |
| CP-7 | Parity harness | Agent | CP-2, CP-6 | todo | `parity/run.py` loads every fixture, runs the engine, writes `parity-report.json` that validates against `parity-report.schema.json` |
| CP-8 | Parity pass (Tier 1) | Agent + Human | CP-7 | todo | Every Tier-1 probe matches at the displayed precision; the difference table is empty or every residue is accepted with a written reason; owner signs off |
| CP-9 | UI + data layer | Agent | CP-6 | doing | Local chart renders the indicators from public candles in **our own** layout; settings dialog generated from specs; no copied branding or assets |
| CP-10 | Release | Agent + Human | CP-8, CP-9 | todo | Licence reviewed, `THIRD-PARTY-NOTICE` complete, no proprietary artifact in the tree, no compliance step skipped |
| CP-R | Optional: RE study of an artifact the owner supplies locally | Human + Agent | CP-3 | done | Owner-provided artifact is inspected **privately**; only findings (a convention, a default) reach `docs/`, never code or assets; written up in `docs/conventions.md` |

**Next:** CP-1 · **Handoff:** [SESSION_HANDOFF.md](SESSION_HANDOFF.md) · **Worklist:** [BACKLOG.md](BACKLOG.md)

> CP-6 and CP-9 are `doing` on purpose: five indicators are implemented and a
> chart runs (`ui/`), but neither is signed off — that needs CP-7/CP-8 and the
> owner's CP-1 catalogue.

---

## What changed from the original brief, and why

The brief asked for CP-0 to commit extracted TradingView assets and to invert the
constraints so reverse-engineering, scraping and asset copying were mandatory. This
plan keeps the checkpoint structure, the gates and the deliverables, and changes
the *source of truth* for each gate:

| Brief asked for | This plan does instead |
|---|---|
| Catalogue the UI by DevTools/network/source inspection | Catalogue by using the product in our own session and writing down what it shows |
| Fixtures from captured live feeds and WebSocket dumps | Fixtures from public exchange candles + consented readings of our own session |
| Conventions extracted from decompiled code | Conventions resolved from observation and published math, marked as such |
| Specs "match TradingView source exactly" | Specs reproduce **observed outputs**; where public math is ambiguous, the ambiguity is listed, not invented over |
| Implementations "direct ports" | Independent implementations of the published definitions |
| Parity by copying | Parity measured against committed probes, with a difference table |
| UI as a visual clone with their assets | Our own UI that plots the same numbers |

The measurable goal is unchanged: **the same numbers on the same bars.** The
evidence path is what changed.

## Tier 1 / Tier 2 scope

- **Tier 1:** SMA, EMA, RSI, MACD, Bollinger Bands, ATR, VWAP.
- **Tier 2:** Stochastic, ADX, Supertrend, Ichimoku.
- **Out of scope:** closed-source community scripts. We cannot read their source
  and will not redistribute their output; an open, documented equivalent that we
  can derive from public math is the substitute.
