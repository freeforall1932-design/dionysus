# Next-session handoff — automated market-analysis harness

**Date:** 2026-12-25 UTC  
**Status:** current next-session project overlay; planning/research only, not a working harness.  
**Snapshot reviewed:** branch `arena/f1c0e2c2-dionysus`, PR #22, commit `d280f86`; branch base `603a0ca`.  
**PR:** [PR #22](https://github.com/freeforall1932-design/dionysus/pull/22).
**Primary next action:** `F-1`, one task at a time, using synthetic offline data.

This file is the current handoff for the next session. `SESSION_HANDOFF.md` is a
separate imported historical source and must not be overwritten or fetched again.

## Problem to carry forward

The previous plan was reviewed and found **not yet optimal or proven complete**.
It describes a possible office/staff architecture, but there is no implemented
end-to-end harness, no automated data-to-chart-to-review acceptance test, and no
validated vision model or adopted office platform. An earlier review also removed
owner evaluation preferences too aggressively; those preferences must remain
visible as evaluation criteria, not be mistaken for personal financial records or
trade instructions.

The central requirement is **no manual data handoff**: the user
should not need to download, upload, paste, or transfer data between staff. After
the owner approves a live source (`O-1`), the data clerk must acquire approved
OHLCV/news directly and pass artifact references through local tools/API to the
chart, quantitative, vision/news, and reviewer staff. The synthetic fixture must
exercise the same artifact interface before any live request.

## Goal and evaluation direction

- Provide 24/7-style analysis/signals from closed bars across `1mo`, `1w`, `1d`,
  `12h`, `8h`, `4h`, `2h`, `1h`, `30m`, `15m`, and `5m`, with related instruments,
  historical pattern recall, and news context.
- Use a deterministic office orchestrator with data, chart, quantitative,
  optional vision, optional news, and reviewer staff; execution remains disabled.
- Treat raw OHLCV and indicator arrays as numeric authority. Vision may describe
  shapes and levels, but must return structured observations with uncertainty and
  evidence references; a deterministic reviewer checks values and timestamps.
- **Vibe-Trading** is the leading office evaluation candidate, while a thin custom
  office and Odysseus remain options. No adoption or installation is approved.
  Its README-described image-attachment path is not proof of candlestick,
  indicator-shape, or vision-model capability.
- **BTC/USDT spot** is a later candidate only, not an approved live source; the
  live-market choice remains deferred until the fixture/data contract and `O-1`
  are accepted. The intended holding horizon is primarily **weeks/months**, while
  day/short-term trading remains in scope; exact horizon and Buy/Sell/Hold semantics
  remain `O-3`.
- Evaluate candlestick/indicator capability before selecting a model. News may be
  handled by the same staff role or a separate event-driven translator.
- Research remains sequential across PineTS, DegenView, AI-Supertrend,
  Vibe-Trading, Hermes/Odysseus, dsh/dsh-Go, and other useful repositories. Use
  the dated research for evidence; do not treat a candidate as adopted.
  TradingView-like presentation is secondary to a working data harness.
- Kronos is an OHLCV/candlestick forecasting candidate, not proof of chart vision
  or indicator-shape recall. STUMPY is a matrix-profile/nearest-neighbor library,
  not an LLM. The exact vision model remains unselected.
- `binance-intel` is an existing read-only reference for spot/futures kline
  endpoints, pure-Python indicators, caching, and an optional LLM adapter. No live
  Binance call was tested; reuse adapter patterns only after approval.

## Boundaries

- Scope is the explicit `repurpose` selection for `workbench/projects/indicator-engine/`;
  the old TradingView app is no longer needed. `trading-stack` was not selected and
  remains unchanged.
- Start with free options; paid alternatives require current pricing, license,
  feature, privacy, and compatibility verification before being presented as facts.
- No live market/news fetch, credentials, orders, trades, or real-capital backtests
  are authorized. No backtests have been run or validated; later validation remains
  gated. No harness or model has been selected or tested.
- Do not change `trading-stack`, perform blanket deletions, use Google Drive for
  reads, writes, or mutations, or take additional destructive action. PR #22 was
  open at the snapshot; do not merge or close it unless explicitly requested.
- Record every new finding in a dated research Markdown file or equivalent
  workspace artifact; write tasks down and execute them one at a time.
- The pasted V2 workflow is historical and unverified; its settings and persona
  are not adopted wholesale. If V2 work resumes, record a separate review against
  the current `PLAN.md`/`BACKLOG.md` before revising the sanitized specification;
  the initial combined artifact is not proof of review-first compliance. Keep only
  the sanitized artifact; do not save, push, or publish the full paste. Exclude
  holdings, wallet details, account figures, personal trading history, KOL/persona
  details, credentials, seeds, and other personal financial/trading details from
  the sanitized artifact.

## Verified gaps at the snapshot

1. `F-1` is not started; the project contains plans and research, not implementation.
2. The automatic source-to-staff artifact flow and its acceptance test are missing.
3. Vision plus numeric readout (`T-2`) and deterministic reviewer behavior are not
   implemented or verified.
4. Multi-timeframe aggregation, related-instrument alignment, causal pattern recall,
   news ingestion, and validation remain unimplemented.
5. Evidence/timestamp/image contracts (`E-1`) and later scorecard/track-record
   validation (`V-3`) still need implementation.

## Data and validation contracts to preserve

- Keep source publication, receipt/ingestion, bar-open, and bar-close timestamps in
  separate explicit fields as applicable. Store immutable raw data separately from
  normalized bars and indicator arrays, with provenance. Models receive compact
  processed evidence, not raw dumps or credentials.
- Later validation must include purged walk-forward testing, fees/spread/slippage,
  a simple baseline, and scorecard sample-size, calibration, cost, and drawdown
  checks. Do not claim performance from a small or tuned sample.

## Open owner decisions

- `O-1`: live target asset/exchange; `O-2`: adoption versus custom build;
  `O-3`: holding horizon and Buy/Sell/Hold semantics; `S-2`: candlestick/indicator
  model and office/harness; `V2-2`: owner review of sanitized agent rules and
  optional memory policy. None is resolved by this handoff.

## Next session sequence — do not parallelize

1. **Recover and read:** read this handoff first, then inspect `git status`,
   `git log -1`, and `gh pr view 22`. Read `PLAN.md` §§7–9, `BACKLOG.md`, and the
   requirement traceability review in
   `../../research/trading-vision-harness-2026-12-25.md`. The snapshot above is not
   the current tip. A fresh checkout may begin at base `603a0ca`; verify the PR
   branch before editing and never commit old-app deletions from that base
   accidentally.
2. **`F-1` first:** build a committed synthetic fixture and data/chart contract.
   Acceptance requires raw closed OHLCV JSON with provenance, two or three
   deterministic indicators, a chart image plus compact numeric JSON, explicit
   timestamp fields, and offline tests through the same artifact-handoff interface.
   One offline command must work without credentials, live requests, orders, or
   manual data transfer between steps.
3. **Then `D-1`/`D-2`, `Q-1`, and `E-1`:** test closed-bar aggregation, timezone and
   session alignment, related instruments, deterministic indicators, and the
   evidence/timestamp/image/reviewer contracts. Keep raw and normalized artifacts
   separate and preserve causal cutoffs.
4. **Then `T-2`:** add chart/vision evidence and numeric readout through automated
   artifact handoff. Return structured observations with uncertainty and evidence
   references; the deterministic reviewer must reject invented numbers, unsupported
   signals, and lookahead.
5. **Only after the offline gate:** confirm owner decisions `O-1`/`O-2`/`O-3` (and
   `V2-2` if V2 policy is resumed), then evaluate `S-2`/`T-4` harness options.
   Prioritize Vibe-Trading evaluation while comparing custom and Odysseus; verify
   exact capabilities, licenses, hardware, compatibility, privacy, and automated
   data handoff before adoption. Do not use live credentials.
6. **Later:** `R-1`, `N-2`/`N-1`, `V-1`, `V-2`, and `V-3` in dependency order. Keep
   paper/execution disabled until the separate owner-approved gates.

Completed work to reuse rather than repeat: the local Drive import, old-app
repurpose/removal, initial repository survey, V2 comparison/sanitized artifact, and
PR #22. Revisit them only when new evidence or owner direction requires it.

## Verification and limits

At snapshot `d280f86`, local checks passed: skills **414**, portable skills **74**,
package tests **5/5**, JSON/diff/link checks, and a verified 29-file skills ZIP;
the GitHub gate also passed. These are repository/documentation checks, **not**
harness or trading acceptance tests. Re-run them after the next edits.

**Not verifiable here:** live exchange/news feeds, dataset quality, vision-model
accuracy, local hardware/provider quotas, complete license/pricing review,
backtest performance, and real trading outcomes.

## Documents to use

- [PLAN.md](PLAN.md) — architecture, data contract, staff model, and task order.
- [BACKLOG.md](BACKLOG.md) — task IDs, dependencies, and owner decisions.
- [STATUS.md](STATUS.md) — current project state and verification limits.
- [../../research/trading-vision-harness-2026-12-25.md](../../research/trading-vision-harness-2026-12-25.md) — dated research and requirement traceability.
- [../binance-intel/README.md](../binance-intel/README.md) — existing read-only data/indicator reference; no live calls verified.
- [V2_PLAN_COMPARISON.md](V2_PLAN_COMPARISON.md) and
  [V2_HARNESS_SPEC.md](V2_HARNESS_SPEC.md) — sanitized V2 review artifacts.
- [SESSION_HANDOFF.md](SESSION_HANDOFF.md) — imported historical source only.
