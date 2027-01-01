# C1/C2 — 300-character capacity arithmetic & authoritative-world decision

**Status:** decision memo (no implementation, no live call, no deployment).
**Branch:** `arena/b480f341-dionysus` · PR #31 open · HEAD `31328ea`.
**Companion board:** `workbench/research/post-p3-findings-and-tasks-2027-01-01.md` §1 C1/C2.

**Evidence discipline:** numbers below are tagged **[documented]** (read from a
crawled/local source), **[declared]** (config policy, not measured), or
**[inferred / unverified]** (arithmetic or assumption needing a live check).
Nothing here is a quota entitlement or a performance measurement.

---

## 1. Short answer

**300 characters ≠ 300 LLM calls per turn.** Tier the cast so only 8–20
characters think on demand, 40–80 wake a few times a day, and 200–250 are
rule-driven with zero API calls **[documented]**
(`workbench/research/hermes-koboldcpp-live-viewer-2027-01-01.md` §2.3).
The real capacity problem is **burst rate, not daily volume**: a simultaneous
wake of 8–20 characters at ~10 s/turn needs up to 48–120 calls/min, while the
declared `npc-sim` lane allows **15 rpm** and the whole shared Gemini project
tier allows **60 rpm** **[declared]**. Therefore the missing mechanism is an
event-driven `next_wake` scheduler that *staggers* wake times and respects the
lane's rpm/queue depth — **not** a fourth rotation engine, and **not** running
all 300 through a global tick.

**C2 recommendation:** Kazusa Gateway (pinned upstream `158ef704`) should be
the **single authoritative world**; the Dionysus Python/TS adapter stays an
offline prototyping and observer-side harness. See §4.

---

## 2. Grounded numbers

| Quantity | Value | Tag | Source |
|---|---|---|---|
| Total world entities | 300 characters + 100 NPCs = 400 | [documented] | `workbench/research/cloud-video-llm-gateway-handoff-2026-12-25.md:16`; `GATEWAY_HANDOFF.md` §F3 |
| Practical cast tiers | 8–20 active LLM / 40–80 periodic LLM / 200–250 deterministic | [documented] | `hermes-koboldcpp-live-viewer-2027-01-01.md` §2.3 |
| Expected daily calls | ~48–260/day from tiers (8–20 + 40–240); research note estimates ~300–500/day | [inferred] from [documented] tiers | same §2.3 |
| `npc-sim` lane ceiling | `rpm: 15`, `tpm: 50000`, 1 Gemini key (`gemini-3.5-flash-lite`), fallback shared OpenAI | [declared] | `litellm-gateway/deploy/rotation_plan.json` |
| `cs-primary` lane ceiling | `rpm: 45`, `tpm: 200000`, 2 Gemini keys, fallback shared OpenAI | [declared] | same; `rpm/tpm` set in `deploy/litellm_config.yaml` |
| Shared Gemini project tier | 60 rpm total (45 + 15); must stay inside it under load | [declared] | `GATEWAY_HANDOFF.md` §F3; `litellm-gateway/README.md` |
| Upstream brain cap | `maxConcurrentBrains` default **16**, max **200** | [documented] | upstream `packages/client/src/index.ts:1595` |
| Adapter starting concurrency | start at 8 concurrent brains; `complete_many(jobs, max_workers=8)` | [documented] | `kazusa/RUNBOOK.md` §4; `adapter/router.py:419` |
| Adapter pacing state | per-lane token bucket + concurrency + daily/weekly budgets, persisted in `state_path` | [documented] | `adapter/router.py` `_Lane` / `Router` |
| Koboldcpp local lane | 1 text request at a time; `--multiuser 10` = 1 running + 9 queued; `--parallelrequests` batching drops for tool calls/reasoning; `/api/extra/perf` exposes queue | [documented] | `koboldcpp.net/docs/api/streaming/`; research note §2.3 |
| Free-tier lanes | `default_pool()` entries marked `unverified=True`; no live provider call ever made | [documented] | `kazusa/adapter/router.py`, `RUNBOOK.md` §5 |
| Async queue requirement | 400-entity sim must not call LiteLLM directly ("a rate limiter is not a job queue"); needs worker queue + backoff/jitter + Batch API | [documented] | `GATEWAY_HANDOFF.md` §F3; `drop-in/.../WORKLIST.md:361` |

---

## 3. Capacity arithmetic — and a correction to RUNBOOK §4

**Correction found:** `kazusa/RUNBOOK.md` §4 says "Start at 8 concurrent brains.
At ~10s/turn that is ~6,400 calls/day ≈ 4.4/min". Those three numbers do not
agree: 8 saturated brains × 10 s/turn = **48 calls/min = 69,120 calls/day**,
not 4.4/min or 6,400/day **[inferred]**. 6,400/day would mean ~2.2 hours of
full 8-brain saturation per day — an unstated duty cycle. Separately, the
research note's "~300–500 LLM calls/day ≈ 3–6/min" conflates a daily average
(0.2–0.35/min) with a burst rate (3–6/min) **[inferred]**.

Cleaned-up bounds:

| Scenario | Calls/min | Calls/day | Against `npc-sim` 15 rpm |
|---|---|---|---|
| Tier average (8–20 active + 40–80 periodic × 1–3/day) | 0.03–0.18 avg | 48–260 | ~1% of cap — huge headroom |
| Moderate burst (3–6/min, as research note intended) | 3–6 | — | fits comfortably |
| **Worst-case simultaneous wake** (8–20 brains × 10 s/turn) | **48–120** | — | **3.2–8× over `npc-sim`; 0.8–2× over shared 60 rpm** → 429s |

**Conclusion [inferred, but robust]:** even the *small* 8–20 active cast can
overrun the declared caps if woken together. `Router`'s token bucket plus
`complete_many(max_workers=8)` enforces local pacing after the fact, but does
nothing to *choose when a character wakes*. That is the gap `next_wake` fills.

**Also unverified:** `tpm: 50000` ÷ ~2,000 tokens/call ≈ 25 calls/min, so rpm
(15) is the binding constraint on `npc-sim` **[inferred]**; real prompt size
and cache-hit rate (80% assumed in RUNBOOK §4) have never been measured.

---

## 4. C2 — the single authoritative world

Options (mutually exclusive — never two authoritative worlds):

| Option | What it means | Verdict |
|---|---|---|
| **A. Upstream Kazusa Gateway is authoritative** | Run `npm run public` + tunnel behind it; Dionysus `adapter/` + `overlay/` stay a standalone offline prototype / test harness; observer events come from upstream `/kazusa/events` | **Recommended.** Upstream already ships `visitor: ["observe"]`, the 403 matrix, `watchesOnly` SSE filtering, `owner-session.ts` HMAC cookie, `watch-view.tsx`, perception coalescing and `maxConcurrentBrains`. Consistent with A1/RUNBOOK §8 and the no-duplicate rule. |
| B. Dionysus Python/TS overlay is authoritative | Extend `adapter/router.py` with numbered-key/429-cooldown delta (~50–100 lines) and build our own observer event stream + viewer auth | **Not recommended.** Reimplements upstream auth/viewer/SSE (duplicate) and would require a live world + verified lanes we do not have. Only revisit if owner explicitly retires upstream Kazusa. |

**Decision needed from owner:** confirm **Option A**, or state Option B explicitly.
Without that decision, C1 implementation should not start. Even under Option A,
the ~50–100 line numbered-key/429-cooldown delta in `adapter/router.py` should
**not** be built unless the owner makes the Python adapter authoritative for
provider calls; the gateway's `rotation_plan.json` already handles key pools
**[declared]**.

**Gates before Option A is real:** B1 (Node 24.16+ exact `npm ci`), B2 (browser
403 matrix + `watch-view` + owner sign-in), B3 (koboldcpp `--jinjatools` and
batching behaviour), A2 live probe (which free lanes actually work).

---

## 5. C1 design sketch — event-driven `next_wake` (no fourth rotation engine)

Reuse existing primitives; add only wake scheduling:

1. **Per-character state:** `tier` (`active` | `periodic` | `background`),
   `next_wake` timestamp, `home_lane`, jitter seed. Persist with the existing
   `Router(..., state_path=...)` state.
2. **Wake triggers** (from already-shipped code, not a global tick):
   - `overlay/src/attention/policy.ts` → `STEER` / `QUEUE_NEXT` for direct or
     urgent address; `DEFER` means no wake.
   - Periodic jittered timer for the 40–80 periodic cast (1–3 turns/day).
   - `overlay/src/npc/scheduler.ts` deterministic updates for the 200–250
     background NPCs: **zero API calls** unless directly engaged.
3. **Admission control at wake time:** choose top-K ready characters where K is
   bounded by `min(available rpm on home lane, max_concurrent, koboldcpp
   /api/extra/perf headroom)`. Spread `next_wake` with jitter so no 1-minute
   window exceeds the declared lane rpm (≤15 for `npc-sim`, ≤60 shared Gemini).
   Send admitted jobs through `complete_many(jobs, max_workers=8)`.
4. **Queue discipline:** if no lane is ready, set `next_wake = soonest_reset`
   from `Router.RateLimited` (already parsed from `Retry-After` / HTTP date in
   P0), not a busy spin. Exponential backoff + jitter per `GATEWAY_HANDOFF.md`
   F3 if a worker queue fronts the gateway.
5. **Offline acceptance tests (hermetic, no keys/network):**
   - 300-character roster with declared 15 rpm cap → no 60-second window has
     >15 LLM calls; deterministic background characters still advance with 0
     provider calls; `DEFER` emits no wake; `RateLimited(soonest_reset)` moves
     `next_wake` forward rather than retrying immediately.

**Explicitly out of scope:** OAuth/CLI credential pools, a fourth rotation
engine, a custom viewer relay, a second authoritative world, and sending all
300 characters to an LLM every tick.

---

## 6. Not verified / next action

- No live provider call, no measured token usage or cache-hit %, no koboldcpp
  process, no Oracle VM, no exact upstream `npm ci`, no browser viewer check.
- All rpm/tpm ceilings are **[declared]**; AI Studio dashboard and
  `free_lane_probe.py` observations are authoritative once run.
- **Owner's next decision:** confirm Option A (upstream Kazusa authoritative).
  Then B1 → A2 live probe → C1 event-driven `next_wake` implementation with
  the offline acceptance tests in §5.5.
