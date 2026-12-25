# Multi-Timeframe Indicator + Pattern-Recall + News Trading System

**Status:** planning and session handoff only. This folder was repurposed on
2026-12-25 from the old clean-room TradingView chart project. The old chart UI
and its dedicated CI are not part of the active project.

## Purpose

Build or adopt a 24/7-style trading analysis and Buy/Sell/Hold signal model that:

- reads 11 timeframes simultaneously on closed bars: `1mo`, `1w`, `1d`, `12h`,
  `8h`, `4h`, `2h`, `1h`, `30m`, `15m`, and `5m`;
- combines technical indicators with correlated or leading instruments rather
  than treating one chart in isolation;
- recalls similar historical indicator shapes and checks how those patterns
  previously resolved;
- interprets breaking news and macro situations into structured context that can
  condition or override the quantitative model; and
- prefers free/open-source software while retaining a comparison of paid
  platforms.

The complete source context is in [SESSION_HANDOFF.md](SESSION_HANDOFF.md). It was
imported from Google Drive as **AI Trading Model & Platform Catalog + Session
Handoff.md** and is preserved verbatim, including its own date and catalog
claims. Those third-party claims have not been independently verified here.
The local Markdown copy is the historical source; no further Drive access is required.
For current next-session work, start with [NEXT_SESSION_HANDOFF.md](NEXT_SESSION_HANDOFF.md).

## Project documents

- [PLAN.md](PLAN.md) — proposed architecture, safety rules, and phased delivery.
- [NEXT_SESSION_HANDOFF.md](NEXT_SESSION_HANDOFF.md) — current next-session overlay: problem, preferences, gaps, and ordered next actions.
- [V2_PLAN_COMPARISON.md](V2_PLAN_COMPARISON.md) — explicit review of the V2 draft against the current plan before sanitization.
- [V2_HARNESS_SPEC.md](V2_HARNESS_SPEC.md) — sanitized V2 agent/harness contract; personal financial state excluded.
- [STATUS.md](STATUS.md) — current state, session log, and verification limits.
- [BACKLOG.md](BACKLOG.md) — remaining tasks and owner decisions.

## Candidate starting direction

No adoption decision has been made. The current proposal is a thin deterministic
office with staff roles for data, charts, quantitative analysis, optional vision,
news interpretation, and review; see [PLAN.md](PLAN.md) §§7–9. Vibe-Trading is the
leading office evaluation candidate, while a custom pipeline and Odysseus remain
options. The intended automation is direct data acquisition and artifact handoff
between staff, without manual data transfer. Freqtrade + FreqAI also remains a
candidate. This is a research proposal, not a claim that the proposed system has
been built or validated.

## Current scope and non-goals

No trading engine, market-data pipeline, news service, signal generator, or live
execution integration is implemented yet. This project is not a TradingView
clone, and it does not provide financial advice or authorize live trading.

The next task is `F-1`: build the synthetic offline fixture and data/chart
contract. BTC/USDT spot is only a later candidate; the primary evaluation horizon
is weeks/months, with day/short-term cases also in scope. The live target
asset/exchange (`O-1`) and adoption versus custom build (`O-2`) remain open; no live
source is approved. See [BACKLOG.md](BACKLOG.md).
