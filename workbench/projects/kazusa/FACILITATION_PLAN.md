> **ARCHIVED (2027-01-01):** This document is a historical snapshot from
> 2026-12-29. The **authoritative plan** is Google Drive `KAZUSA_PLAN.md`
> (Dec 31, 2026), which explicitly replaces `PLAN` / `PROVIDERS` / `SWARM`.
> Current executable work is tracked in `WORKLIST.md`; setup in `RUNBOOK.md`.
> Do not treat the "Where things stand" table or Phase numbers below as current.

# Kazusa simulation — facilitation plan

**Branch:** `arena/08425ca9-dionysus` · **Date:** 2026-12-29 · **Author:** Agent session

This plan turns the 2026-12-24 research handoff (see `README.md` → *Dionysus
research*) into an executable path for actually moving the Kazusa simulation
project forward. It supersedes no research; it converts the conclusions into
work we can start, and flags what is blocked by this sandbox.

---

## 1. Where things stand

| Item | State |
|---|---|
| `workbench/projects/kazusa/` | Exists; contains only `README.md` |
| `upstream/` submodule (`f1yingbanana/kazusa`) | **Uninitialized** (gitlink `158ef704…` present, tree not checked out) |
| Research audits | **Complete**: town/provider, local-first authority, implementation feasibility, free-provider integrations |
| Prototype code | **None** — "the Kazusa prototype itself is not implemented yet" (README) |
| Unit-test checkpoint | 615 passed / 1 skipped, run against a **temporary npm SDK substitute**, not the exact locked build |
| Live world / local model / real provider call | **Never run** |

**Conclusion of the research (binding for this plan):** the 500-agent target is
not established. The endorsed starting point is a **local-first,
single-authoritative-world prototype with a small active cast and deterministic
background NPCs**.

---

## 2. What "facilitate" means here

Enable the *safe* prototype path, in three separable authorities that must not
be conflated:

1. **Inference authority** — which machine/provider generates text + action proposals.
2. **World-state authority** — which process orders and commits valid world changes (Kazusa's central clock + DB transactions).
3. **Interaction approval** — who validates a proposed tool call / state mutation before commit.

Model output proposes; the world process validates and orders. Inference may run
on many local workers; world authority stays central. No blockchain/PoW: world
authority is a single process, not a consensus protocol.

---

## 3. The Dionysus overlay (what we actually build)

Keep the submodule pinned; build our additions as a **reviewable overlay** under
`workbench/projects/kazusa/overlay/` (not inside `upstream/`). Components:

| Component | Purpose | Reuses from Kazusa |
|---|---|---|
| `provider/` thin adapter | OpenAI-compatible client; sticky routing; honor `Retry-After`; never replay a partial tool call on another credential | `binance-intel/bintel/llm.py` pattern; Kazusa `providers/custom.ts` |
| `npc/` deterministic scheduler | Background NPCs run on schedules/state machines; become LLM-driven only when directly engaged | Kazusa `start_task`/`delay_task` leases + `createWakeSchedule` |
| `attention/` policy | Categorical `WAKE`/`DEFER`/`IGNORE`/`QUEUE_NEXT` decision; no yes/no model call per routine event | Kazusa perception coalescing + `wake_decision` |
| `clock/` dilation overlay | Interaction-triggered `setSpeed(0.4)` with per-turn restoration + max-concurrent-request budget | Kazusa `Clock.setSpeed` |
| `context/` budget policy | Real ≤6K *total* context via custom compaction (not just the 6K chat tail) | Kazusa context assembly + `maxContextTokens` |
| `world/` validation | Validate + order action proposals; reject conflicting mutations; optional signed approval/audit | Kazusa clock + transaction patterns |

All of the above are **testable with mock/fake providers** — no network, no keys.

---

## 4. Phased roadmap (with sandbox-feasibility flags)

Legend: ✅ doable in this sandbox · 🟡 partial · 🔴 blocked here (owner machine/key needed)

- **Phase 0 — Runtime provisioning.** Node 24.16+ (or 26.1+), exact `npm ci`,
  re-run focused unit tests + main-plugin typecheck.
  🔴 **Blocked in sandbox**: nodejs.org egress not allowed, and the locked
  OpenClaw tarball redirects to `release-assets.githubusercontent.com` (not
  permitted). → Run on the owner's machine / CI.

- **Phase 1 — Source checkout + re-verify.** `git submodule update --init
  --recursive`; re-run the 615-test checkpoint against the exact pinned build.
  🟡 `submodule update` works here (github.com egress confirmed); exact `npm ci`
  is still 🔴. Substitute-based re-run is 🟡.

- **Phase 2 — Overlay scaffold + unit tests.** Author the components in §3 with
  **mock providers** and real unit tests (attention, clock restoration, ≤6K
  compaction, mutation-rejection, 429/Retry-After backoff, budget enforcement).
  ✅ **Fully doable in this sandbox** — pure code, no network/keys. This is the
  highest-value work we can do *right now*.

- **Phase 3 — Hosted inference (revised 2026-12-29).** Owner has no spare GPU
  hardware, and a small local model is a quality step down from the free live
  demo (Gemma 4 31B via OpenRouter/OpenRP). Primary inference is therefore
  **one owned Google AI Studio project (free tier), model `gemini-helium`**,
  via Google's OpenAI-compatible endpoint — preset implemented + mock-tested in
  `overlay/src/provider/google.ts` (33/33 tests), plus an A/B prompt harness
  (`overlay/src/benchmark/`, `npm run ab`) to compare Helium / Flash-Lite /
  Gemma 4 on fixed in-world scenarios once a key is available. 🔴 Live call needs the
  owner's `GEMINI_API_KEY` + network. Local KoboldCpp/Ollama/LM Studio demoted
  to optional offline fallback behind the same adapter. Limits are per
  project/model/tier (AI Studio shows yours).

- **Phase 4 — One small world, end-to-end (mocked + measured).** Stand up a
  single authoritative world with a small cast; measure calls, tokens, latency,
  memory *before* scaling. 🟡 Mocked run ✅; real measurement 🔴.

- **Phase 5 — Owned cloud fallback.** Add an *explicitly owned* provider/project/
  key within published limits, with mocked 429 + failure tests. Keys stay in env
  vars / secret manager, never in Git. 🔴 Needs an owned key.

- **Phase 6 — Scale the cast.** Only after Phase 4 measurements justify raising
  `maxConcurrentBrains` (default 16) or widening the LLM cast. 🔴 Gated on data;
  the 350+150 / 500-agent target remains **unvalidated**.

---

## 5. What I can do in THIS sandbox immediately (Phase 2)

1. Initialize the submodule so the pinned Kazusa source is available to read
   (`git submodule update --init --recursive`).
2. Scaffold `workbench/projects/kazusa/overlay/` with the six components above,
   each backed by a mock/fake provider and unit tests.
3. Add a `run-tests` path that needs no network or keys.
4. Write an owner-run `RUNBOOK.md` for Phases 0/3/4/5 on their own machine
   (Node 24, local model or owned key, exact `npm ci`).
5. Keep every key/provider credential out of Git (`.gitignore` already covers
   `google_drive/` and `node_modules/`; add `*.env`, `.state/` if used).

---

## 6. Definition of done — first prototype

- [ ] One authoritative world runs; small active cast + deterministic background NPCs.
- [x] Mock-provider suite green: attention, clock restoration, ≤6K compaction,
      mutation rejection, 429/Retry-After, budget enforcement. (Phase 2, 25/25)
- [ ] A real (local or owned) provider call succeeds through the adapter.
- [ ] Calls/tokens/latency/memory measured; `maxConcurrentBrains` decision justified by data.
- [ ] No credential in Git; every key comes from the environment.

---

## 7. Guardrails (explicitly NOT to do)

- ❌ Multi-account / multi-key / multi-project quota partitioning.
- ❌ VPN or IP rotation to disguise provider origin.
- ❌ Replaying a partially generated tool call on another credential.
- ❌ Prometheus/PoW / decentralized-consensus authority layer for a single-owner prototype.
- ❌ Committing provider keys, `.env`, or `.state/` to Git.
- ❌ Treating the 615-test checkpoint (substitute SDK) as exact-lock certification.

---

## 8. Open questions for the owner

1. Do you have a machine that can run **Node 24.16+** and (optionally) a local
   model or an **owned** provider key? That determines whether Phases 0/3/5 are
   owner-run vs. stalled.
2. Target cast size for the *first* prototype — research recommends starting
   small (handful of active LLM characters). Is "small" acceptable as v1, with
   scale gated on measurement?
3. Preferred local inference engine (Ollama / LM Studio / KoboldCpp) once Phase 3 begins?
4. Should I proceed now with **Phase 2 (overlay scaffold + mock tests)** in this
   sandbox, or hold until you can also run Phases 0/3 locally?
