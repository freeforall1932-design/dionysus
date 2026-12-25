# BACKLOG — Multi-Timeframe Trading Analysis System

**Status legend:** `done` = completed in this scaffold; `blocked` = waiting on an
owner decision or evidence; `none` = not started.

| ID | Item | Status | Depends on | Notes |
|---|---|---|---|---|
| H-1 | Import the Google Drive session handoff | **done** | — | Preserved as `SESSION_HANDOFF.md` |
| H-2 | Repurpose the old TradingView chart project | **done** | — | Old app and dedicated CI removed; new handoff-based documents added |
| F-1 | Build the synthetic offline fixture and data/chart contract | **none** | — | First implementation task; no live request; use the same artifact interface for later automatic staff handoff |
| S-1 | Document office/staff responsibilities and harness boundary | **done** | — | Proposal recorded in `PLAN.md` §7; no harness or model installed |
| V2-1 | Compare the V2 draft with the current plan and write a sanitized specification | **done** | — | Review: `V2_PLAN_COMPARISON.md`; sanitized output: `V2_HARNESS_SPEC.md`; full paste excluded |
| V2-2 | Owner review of sanitized agent rules and optional memory policy | **blocked** | Owner | No live data, credentials, or execution authorized |
| S-2 | Select the candlestick/indicator model and office/harness | **blocked** | T-2 in the research handoff | Prioritize Vibe-Trading evaluation; compare custom/Odysseus; verify candlestick/indicator and vision capability, license, image input, hardware, compatibility, and automated data handoff; news may be same or separate staff |
| O-1 | Choose the live target asset and exchange | **blocked** | After the synthetic fixture | BTC/USDT spot is a later candidate only; no live source approved |
| O-2 | Choose adoption versus a custom build | **blocked** | O-1 | Vibe-Trading is the leading evaluation candidate; compare custom and Odysseus before adoption |
| O-3 | Define holding horizon and Buy/Sell/Hold semantics | **blocked** | Owner | Primary weeks/months holding horizon; day/short-term cases also in scope; confirm exact semantics before labels/validation |
| D-1 | Build causal closed-bar multi-timeframe data ingestion | **none** | F-1 | Use the synthetic fixture first; add raw/normalized storage and source metadata |
| D-2 | Test canonical timeframe aggregation and related-instrument alignment | **none** | D-1 | Cover timezone, closed bars, session calendars, and deduplication |
| Q-1 | Implement indicator and cross-asset features | **none** | D-2 | Start with a small, testable feature set |
| E-1 | Define machine-readable evidence, timestamp, and image-inventory contracts | **none** | D-2, Q-1 | Separate publication, receipt/ingestion, bar-open, and bar-close fields; cover image deduplication/transcription and reviewer verdicts |
| R-1 | Prototype historical pattern recall | **none** | D-2, Q-1 | Use past-only analogs and deduplicate overlapping candles |
| N-2 | Define official news sources and receipt-time schema | **none** | O-1, O-2, E-1 | RSS/Atom and SEC EDGAR are candidates; keep publication and receipt times separate |
| N-1 | Add news ingestion and structured translator output | **none** | N-2 | Deduplicate headlines and align by receipt time |
| V-1 | Run purged walk-forward and cost-aware validation | **none** | R-1, N-1, O-3, E-1 | Include fees, spread, slippage, and a simple baseline |
| V-2 | Complete dry-run/paper-trading evaluation | **none** | V-1 | No live execution before this gate |
| V-3 | Build scorecard and track-record validation | **none** | V-1 | Add sample-size, calibration, cost, and drawdown checks; no claims from small or tuned samples |
