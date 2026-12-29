# Kazusa overlay — Phase 2 scaffold

Dionysus-side overlay for the Kazusa local-first simulation prototype.
Implements the plan in [`../FACILITATION_PLAN.md`](../FACILITATION_PLAN.md) §3–§4
(Phase 2: overlay scaffold + mock-provider unit tests).

## Design rules (from the 2026-12-24 research audits)

- One **authoritative world** process validates and commits mutations; model
  output only *proposes*.
- Small active LLM cast + **deterministic background NPCs** that become
  LLM-driven only when directly engaged.
- Local-first inference; optionally an *owned* cloud fallback. **No**
  multi-account / key-pool designs, no quota evasion.
- A failed mid-completion is **never replayed** on another credential (that
  would duplicate a world mutation).
- Total context capped at **≤ 6K tokens** (not just a 6K chat tail).
- Interaction-triggered clock dilation to **0.4×** with a concurrent-request
  budget (dilation slows sim-time; the budget protects provider quota).

## Layout

| Path | What it is | Kazusa upstream analogue |
|---|---|---|
| `src/types.ts` | Self-contained domain types (no `@kazusa/client`/`openclaw` imports) | `clock/types.ts`, `perception/types.ts` |
| `src/provider/adapter.ts` | `ProviderAdapter`, `OpenAICompatibleAdapter` (injected fetch), `MockProvider`, `withRetryAfter` | `providers/custom.ts` |
| `src/provider/router.ts` | Sticky per-character routing | — |
| `src/npc/scheduler.ts` | Deterministic activity leases + single next-wake + `shouldUseLlm` | `start_task`/`delay_task`, `createWakeSchedule` |
| `src/attention/policy.ts` | Categorical `STEER`/`QUEUE_NEXT`/`DEFER`/`IGNORE`, no per-event model call | `AttentionAction` |
| `src/clock/dilation.ts` | 0.4× dilation, nested restoration, request budget | `Clock.setSpeed` |
| `src/context/budget.ts` | Hard ≤6K total-context compaction (drop oldest, flag infeasible system prompt) | `maxContextTokens` / `tailTokens` (see caveat) |
| `src/world/validation.ts` | Signature check, conflict rejection, hash-chained audit log | clock + transaction patterns |

Upstream constants mirrored: `maxConcurrentBrains` default **16**,
`maxContextTokens` 64_000 (min 16_000), `tailTokens` 6_000,
`decisionMaxTokens` 24_000.

## Run

Requires Node ≥ 18 (tested on Node 22 in the sandbox) and the public npm
registry only — **no keys, no network at test time** (tests use `MockProvider`
and injected fetch/sleep).

```sh
npm install
npm run typecheck   # tsc --noEmit
npm test            # vitest run — 33 tests, 8 files
npm run ab -- --mock                                   # offline A/B harness demo
npm run ab -- --candidates helium,flash-lite,gemma     # live A/B (needs GEMINI_API_KEY)
```

## Capacity math (Google, one project)

Google limits are **per project, per model** (RPM / input-TPM / RPD; RPD resets
midnight Pacific) — extra keys in one project add nothing. Reported free-tier
observation (Dec 2026, verify in your AI Studio project): `gemini-helium`
≈ 5 RPM / 20 RPD; `gemini-3.5-flash-lite` ≈ 15 RPM / 500 RPD. Calls/day =
LLM-driven agents × turns/agent/day:

| Scenario | Calls/day | Helium free (20/day) | Flash-Lite free (500/day) |
|---|---|---|---|
| 300 chars × 1 turn/day | 300 | ✘ (~15 days per turn each) | ✔ fits |
| 300 chars × 5 turns/day | 1,500 | ✘ | ✘ → paid Tier 1, same project |
| 300 + 100 NPCs, NPCs deterministic | +0 | — | — |
| 400 all-LLM × 1 turn/day | 400 | ✘ | ✔ barely, no headroom |

Legitimate scale path: upgrade the **same** project to paid Tier 1 (billing +
usually $5 prepay; Tier 2 at $100 prepay) instead of multiplying projects.
At our ≤6K-token cap, ~2,000 calls/day costs roughly $5/day on Flash-Lite or
~$20–25/day on Helium (thinking tokens add uncertainty). NPCs stay
deterministic: 50–100 NPCs cost **zero** extra API quota.

## Status / not yet done

- ✅ Phase 2 scaffold + hermetic unit tests (28 passing).
- ⏳ Phase 0/1 exact-lock verification needs Node 24 + the locked OpenClaw
  tarball on the owner machine (blocked by sandbox egress).
- ⏳ Phase 3 local inference (Ollama/LM Studio/KoboldCpp) and Phase 5 owned
  cloud fallback need owner hardware/keys — the `OpenAICompatibleAdapter`
  already speaks the chat-completions shape those engines expose.
- ❌ The 500-agent (350 + 150) target is **not** implemented or validated;
  scale is gated on Phase 4 measurements.
