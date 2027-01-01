# Kazusa overlay — Phase 2 scaffold

Dionysus-side overlay for the Kazusa local-first simulation prototype.
Implements the plan in [`../FACILITATION_PLAN.md`](../FACILITATION_PLAN.md) §3–§4
(Phase 2: overlay scaffold + mock-provider unit tests).

## Design rules (from the 2026-12-24 research audits)

- One **authoritative world** process validates and commits mutations; model
  output only *proposes*.
- Small active LLM cast + **deterministic background NPCs** that become
  LLM-driven only when directly engaged.
- Local-first inference; optionally an *owned* cloud fallback.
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
| `src/simulation/miniature.ts` | Compact Abydos-style fixture and world loop composing the real overlay policies | small-cast/local-first test harness |
| `src/simulation/cli.ts` | Offline JSON trace of the miniature scenarios | — |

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
npm test            # vitest run — 65 tests, 9 files (verified 2027-01-01)
npm run miniature   # offline Abydos miniature JSON trace
npm run ab -- --mock                                   # offline A/B harness demo
npm run ab -- --candidates helium,flash-lite,gemma     # live A/B (needs GEMINI_API_KEY)
```

## Compact Abydos miniature

`src/simulation/miniature.ts` is an **original fictional policy-test fixture**,
not canonical Abydos lore and not the actual Kazusa runtime. The Kazusa engine
repository and world lore are separate: the engine has starter/test data, while
the selected world's cast, map, wiki, and memories come from its own world
repository or downloaded package. This fixture does not load that package and
must not supply lore for the actual Kazusa harness. It contains three invented
regions within 150 metres of one another, three invented cast members, and four
invented background NPCs: a robot villain, a thug, a dog merchant, and a
businessman. It composes the local scheduler, attention policy, clock, context
budget, provider retry wrapper, and world validator rather than reimplementing
them. The public [Kivotos world repository](https://github.com/openrp-worlds/kazusa-cute-and-funny-world-of-kivotos)
contains real Abydos material, but it is not imported here.

The 11 tests in `test/miniature.test.ts` simulate what each check is for:

| Scenario | What it proves |
|---|---|
| Nearby regions and sparse population | Region proximity and small-cast/NPC topology |
| Routine background chatter | No provider call; deterministic NPC behavior |
| Direct address to a busy NPC | `STEER` engages the NPC despite its lease |
| Urgent active-cast event | `QUEUE_NEXT` permits one model turn |
| Routine active-cast chatter | `DEFER` avoids spending a model turn |
| Lease advancement | Correct next-wake time after simulation time advances |
| Interaction burst | Clock dilation and concurrent-request budget |
| Repeated dialogue | Context compaction retains the latest message |
| Provider 429 | Retry honors injected `Retry-After` backoff |
| Partial completion | No replay/duplication after a non-replayable failure |
| Sensitive world mutation | Approval, conflict rejection, and audit commit |

Run only this suite with `npx vitest run test/miniature.test.ts`, or inspect the
same offline trace with `npm run miniature`. No keys, network, Docker, Oracle
VM, or live provider are needed.

## Capacity math (Google, one project)

Google limits are **per project, per model** (RPM / input-TPM / RPD; RPD resets
midnight Pacific), so every figure below is a per-project figure. Reported
free-tier observation (Dec 2026, verify in your AI Studio project): `gemini-helium`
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

- ✅ Phase 2 scaffold + hermetic unit tests (65 passing, verified 2027-01-01).
- ⏳ Phase 0/1 exact-lock verification needs Node 24 + the locked OpenClaw
  tarball on the owner machine (blocked by sandbox egress).
- ⏳ Phase 3 local inference (Ollama/LM Studio/KoboldCpp) and Phase 5 owned
  cloud fallback need owner hardware/keys — the `OpenAICompatibleAdapter`
  already speaks the chat-completions shape those engines expose.
- ❌ The 500-agent (350 + 150) target is **not** implemented or validated;
  scale is gated on Phase 4 measurements.
