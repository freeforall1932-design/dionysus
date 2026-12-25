# Next-session handoff — automated market-analysis harness

**Date:** 2026-12-25 UTC  
**Status:** current next-session project overlay; planning/research only, not a working harness.  
**Snapshot reviewed:** branch `arena/f1c0e2c2-dionysus`, PR #22, commit `d280f86`; branch base `603a0ca`.  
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

- Analyze closed bars across `1mo`, `1w`, `1d`, `12h`, `8h`, `4h`, `2h`, `1h`,
  `30m`, `15m`, and `5m`, with related instruments, historical pattern recall,
  and news context.
- Use a deterministic office orchestrator with data, chart, quantitative,
  optional vision, optional news, and reviewer staff; execution remains disabled.
- Treat raw OHLCV and indicator arrays as numeric authority. Vision may describe
  shapes and levels, but must return structured observations with uncertainty and
  evidence references; a deterministic reviewer checks values and timestamps.
- **Vibe-Trading** is the leading office evaluation candidate, while a thin custom
  office and Odysseus remain options. No adoption or installation is approved.
  Its README-described image-attachment path is not proof of candlestick,
  indicator-shape, or vision-model capability.
- **BTC/USDT spot** is a later candidate only, not an approved live source. The
  intended holding horizon is primarily **weeks/months**, while day/short-term
  trading remains in scope; exact horizon and Buy/Sell/Hold semantics remain `O-3`.
- Evaluate candlestick/indicator capability before selecting a model. News may be
  handled by the same staff role or a separate event-driven translator.

## Boundaries

- Start with free options; paid alternatives require current pricing, license,
  feature, privacy, and compatibility verification before being presented as facts.
- No live market/news fetch, credentials, orders, trades, or real-capital backtests
  are authorized. No harness or model has been selected or tested.
- Do not change `trading-stack`, perform blanket deletions, or use Google Drive for
  reads, writes, or mutations.
- The pasted V2 workflow is historical and unverified. Keep the separate review
  (`V2_PLAN_COMPARISON.md`) and sanitized specification (`V2_HARNESS_SPEC.md`);
  do not save or publish the full paste or personal financial/trading details in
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

## Next session sequence — do not parallelize

1. **Recover and read:** inspect the current branch, PR head, and working tree. Read
   `PLAN.md` §§7–9, `BACKLOG.md`, and the requirement traceability review in
   `../../research/trading-vision-harness-2026-12-25.md`. A fresh checkout may begin at
   base `603a0ca`; verify the PR branch before editing and never commit old-app
   deletions from that base accidentally.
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
5. **Only after the offline gate:** resolve owner decisions `O-1`/`O-3`, then evaluate
   `S-2`/`T-4` harness options. Prioritize Vibe-Trading evaluation while comparing
   custom and Odysseus; verify exact capabilities, licenses, hardware, compatibility,
   privacy, and automated data handoff before adoption. Do not use live credentials.
6. **Later:** `R-1`, `N-2`/`N-1`, `V-1`, `V-2`, and `V-3` in dependency order. Keep
   paper/execution disabled until the separate owner-approved gates.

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
- [V2_PLAN_COMPARISON.md](V2_PLAN_COMPARISON.md) and
  [V2_HARNESS_SPEC.md](V2_HARNESS_SPEC.md) — sanitized V2 review artifacts.
- [SESSION_HANDOFF.md](SESSION_HANDOFF.md) — imported historical source only.
