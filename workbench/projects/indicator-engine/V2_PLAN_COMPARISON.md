# V2 draft versus current plan — explicit review record

**Prepared:** 2026-12-25 UTC
**Status:** review completed before the sanitized specification was revised.
**Inputs reviewed:** `PLAN.md`, `BACKLOG.md`, and the high-level requirements in the
user-pasted V2 draft. Market, account, and persona claims were not used as facts.
This review record is sanitized and excludes personal financial state.

## Review method

Each requirement was classified as **keep**, **adapt**, **exclude**, or **owner
decision**. The current plan and backlog determine the implementation order; the V2
draft is treated as a requirements input, not as authorization for live data or trades.

The sanitization boundary applies to the V2 artifact. Project-level evaluation
preferences remain in the working plan/research; this record and specification
exclude personal financial state and the full paste.

## Comparison findings

| Area | Current plan / backlog | V2 requirement | Review decision |
|---|---|---|---|
| Office | `PLAN.md` §7 defines a deterministic office with specialist staff | V2 describes an all-in-one analyst/trader/manager persona | **Keep current office.** Models remain optional staff; do not replace the deterministic core with one persona |
| Data and causality | `PLAN.md` §§2–3 and `D-1`/`D-2` require closed bars, provenance, and past-only analogs | V2 requires primary sources, real timestamps, and stale-cache checks | **Adapt and adopt.** Add explicit source, publication, receipt, bar-open, and bar-close fields |
| Technical analysis | `PLAN.md` §2 and `Q-1` call for deterministic indicators and tested features | V2 requires Python TA and arithmetic/sign sanity checks | **Adopt.** Add formula, warm-up, smoothing, and sign-convention tests |
| Vision and screenshots | `PLAN.md` §7 defines chart PNG plus compact numeric JSON and a deterministic reviewer | V2 requires image inventory, deduplication, and compact transcription | **Adapt.** Keep raw numbers authoritative; add image inventory and compact evidence transcription |
| News | `PLAN.md` §2 and `N-1`/`N-2` define event-driven structured news context | V2 includes news, filings, and third-party signal forensics | **Adapt partially.** Use official sources and receipt time; exclude personal/KOL registries |
| Validation | `PLAN.md` §4 and `V-1` require purged walk-forward, costs, and a baseline | V2 requires ledger, scorecard, and backtest hygiene | **Adopt.** Add scorecard/track-record requirements as a later validation task; do not claim results without samples |
| Execution | `PLAN.md` §4 and `V-2` keep execution behind paper/validation gates | V2 describes executable plans and order settings | **Exclude from this phase.** No orders; any future execution requires a separate owner gate |
| Privacy and memory | Current handoff is local documentation | V2 includes persona, recall, and account state | **Exclude personal state.** Optional memory needs consent, expiration, and storage outside Git |
| Delivery order | `BACKLOG.md` starts with `F-1`, then data/indicator/validation tasks | V2 is a broad end-to-end workflow | **Keep current order.** `F-1` remains first; V2 review is a separate documentation task |

## Gaps found in the current plan

The review found that the current plan does not yet explicitly define:

- a machine-readable evidence contract for model observations and reviewer verdicts;
- separate publication, receipt, bar-open, and bar-close timestamps;
- image inventory/deduplication and compact transcription requirements;
- consent, expiration, and external storage rules for optional memory;
- a track-record/scorecard work item with sample-size and calibration checks.

These are documentation additions for the sanitized specification, not implemented
features. They do not change the existing `F-1` acceptance gate. Follow-up tracking
is explicit in `BACKLOG.md`: `E-1` covers the evidence/timestamp/image contracts,
and `V-3` covers the later scorecard/track-record validation. The sanitized
specification records publication, receipt/ingestion, bar-open, and bar-close times
as separate fields.

## Review outcome

The sanitized specification should be treated as an **overlay of generic requirements**,
not a replacement for `PLAN.md` or `BACKLOG.md`. No live asset/source, model, harness,
credentials, order path, or personal financial state is approved by this review.
