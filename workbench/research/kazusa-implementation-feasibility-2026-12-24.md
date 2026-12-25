# Kazusa implementation feasibility check

**Date:** 2026-12-24

**Question:** what can be implemented on the current Kazusa checkout, and what is feasible under the local-first/free-tier constraints?

**Verdict:** **GO for a small local-first prototype; CONDITIONAL for an explicitly owned cloud fallback; NO-GO as an evidence-based claim for 350 characters + 150 NPCs, 500 agents, or BTC-like decentralized authority.** This is a source and focused unit-test check with explicit runtime limitations, not a live Kazusa deployment.

## What is already reusable

| Capability | Feasibility | Evidence and boundary |
|---|---|---|
| Pin and run the existing Kazusa world | **High for source/unit reuse; live deployment unverified** | The submodule is clean at upstream `main` `158ef70454b8beaa323fa1bcc02884b465de5d8a`; Kazusa is Apache-2.0 and supports local Ollama, LM Studio, and OpenAI-compatible providers according to its README. Focused unit tests were run with a clearly identified npm SDK substitute; the exact locked release and a live world remain unverified. |
| Simulation clock, perception, context assembly, and model selection | **High for reuse** | Existing source includes clock speed/hold/advance, event-driven perception/coalescing, context budgets, per-character/world model selection, and shared brain slots. Reuse is feasible; the proposed policies are not automatically present. |
| Small active LLM cast with deterministic background characters | **Medium; needs a small policy overlay** | Kazusa has per-character model selection and concurrency controls, but no reviewed prototype policy for the requested cast split. Start with a small cast and deterministic schedules/state machines for background NPCs; measure before expanding. |
| Local inference through a compatible HTTP API | **Medium to high after a hardware/model probe** | Kazusa documents local provider support. The existing `workbench/projects/binance-intel/bintel/llm.py` is a useful Python client pattern, but it is not a drop-in TypeScript adapter for Kazusa. Port a thin adapter and test the selected model's chat/tool behavior. |
| One authoritative world with validated action proposals | **Medium; needs an explicit overlay** | Kazusa has database transaction patterns and a central clock/state model, but a general interaction-approval/audit policy must be defined and tested. Keep inference separate from world-state commits. |
| Explicit cloud fallback | **Conditional** | Use one owned provider/project/key within published limits. Actual model route, quota, and provider behavior are unverified; do not pool accounts/keys or use evasion techniques. |

## Runtime checkpoint (2026-12-24)

The first full `npm ci` did **not** complete. Node `24.16.0` was installed in the temporary `/tmp/kazusa-node24` prefix, but the locked OpenClaw tarball redirects from `github.com` to `release-assets.githubusercontent.com`, which this sandbox does not allow. A workspace-scoped `npm ci` then installed 224 registry packages for the root tools, Kazusa client, and Kazusa plugin. The system Node remains `22.22.3`; the temporary Node runtime must be recreated if `/tmp` is cleared.

Kazusa imports `openclaw/plugin-sdk/*` in the tested code, so a temporary `/tmp/kazusa-test-runtime` also contains npm `openclaw@2026.10.5` and the three Discord packages, with lifecycle scripts disabled. They are linked into Kazusa's ignored `node_modules`. This is **not the locked NakedClaw tarball**: npm and the lockfile have different tarball integrity values. No Kazusa manifest or lockfile was changed.

| Check | Result |
|---|---|
| Clock, perception, context-engine, brain-slot, and run-limit suites | **20 files, 391 tests passed** with the temporary npm SDK substitute. |
| Taskman, location, sleep, and decision suites | **20 files, 224 tests passed, 1 skipped** with the same substitute. |
| Combined focused result | **40 files, 615 tests passed, 1 skipped**; this is unit-level evidence, not a live-world or exact-lock certification. |
| `custom-providers` TypeScript project | **Passed.** |
| Main plugin TypeScript project | **Not passing under the substitute:** 33 errors, concentrated in context-engine types such as `systemPrompt`, `runId`, and `owned-system-prompt`. Rerun against the exact locked OpenClaw build before treating this as a source result. |
| Full application install, GitHub Actions, live model/provider call, Google key, and live world | **Not run / not verified.** |

## What is not just configuration

1. **Interaction-triggered 0.4x dilation:** `Clock.setSpeed(0.4)` exists, but the automatic interaction trigger, per-turn restoration, and burst control do not. This is a small policy with tests, not a free quota solution.
2. **A ≤6K total-context policy:** `maxContextTokens` defaults to 64,000 and its schema minimum is 16,000. The separate fixed `tailTokens: 6_000` is only a chat-tail allowance, not a total request cap. A true ≤6K total policy requires custom compaction/context assembly or a lower-level change.
3. **A large-cast scheduler:** the default `maxConcurrentBrains` is 16. Although the schema allows values up to 200, that is not evidence that 350 characters + 150 NPCs or 500 agents can run. A resource-aware scheduler and measured hardware/provider capacity are required.
4. **BTC-like decentralized authority:** this is a new distributed-systems project involving consensus, networking, Sybil resistance, fork handling, and deterministic state transitions. It is not a reasonable first prototype on Kazusa.

## Feasibility by target

| Target | Check result |
|---|---|
| Small local-first world with a limited LLM cast | **Feasible to start**, subject to Node/dependency setup and a hardware/model probe. |
| Local Ollama, LM Studio, or KoboldCpp inference | **Plausible**, because Kazusa documents compatible providers; actual model compatibility, tool calls, throughput, and memory are unverified. |
| Optional cloud fallback on a free tier | **Conditionally feasible**, only after checking the exact provider/model/project limits. No live quota was queried. |
| Interaction-triggered 0.4x dilation | **Implementable as a reviewed overlay**, with clock restoration and request-budget tests. |
| ≤6K total context | **Requires new policy/code; not a settings-only change.** |
| 350 characters + 150 NPCs / 500 agents | **Not established; do not commit to this target yet.** |
| Decentralized/BTC-like interaction approval | **Not feasible for the initial prototype; high complexity and no quota/ban-avoidance benefit.** |

## Runtime gates before implementation

- Kazusa's README documents Node.js **24.16+ (or 26.1+)**. The system Node is **22.22.3**, but the temporary Node **24.16.0** runtime satisfies the requirement for the checks above.
- A scoped dependency install and temporary SDK substitute are present; the exact locked `npm ci` and main-plugin typecheck still need an environment that can fetch the GitHub release asset.
- No local model, provider key, Colab runtime, GitHub Actions run, or live world was started. Hardware VRAM/RAM, model download size, tool support, and tokens/second remain unknown.
- Keep the submodule pinned until the exact runtime and tests are working; then review any downstream overlay separately.

## Cheap activity triggers: use the existing simulation clock first

Kazusa already contains more of the requested machinery than the earlier static check assumed. `start_task` and `delay_task` write durable activity leases; `createWakeSchedule` keeps one simulation-time timer for the soonest lease end; and the idle supervisor wakes idle or expired activities. The supervisor defaults to a 60-second real-time interval and two agents per tick (scaled with clock speed), so it is not a per-activity polling loop. A paused clock arms no wake timer. The cheap design is therefore **deterministic event/timer first, categorical attention decision only when needed**, rather than a yes/no model call for every routine event.

| Activity | What is already present | Recommended cheap policy |
|---|---|---|
| Sleeping and waking | A `sleeping` lease and its end wake; sleep consolidation runs when a sufficiently long sleep starts (defaults: 180 minutes, at most once per 720 simulated minutes). | Use the lease-end timer for morning/wake. Do not poll sleeping characters with a yes/no model. External stimuli can use the existing idle `wake_decision` (`WAKE`, `DEFER`, `IGNORE`) or a deterministic ignore/queue rule. |
| Dreaming | `reflect` accepts an optional `dream`, and the sleep-consolidation skill writes it to the day page. Consolidation is part of the bedtime turn, not a separate nightly timer. | Reuse that bounded bedtime consolidation for a generated dream. If a cheap deterministic dream is wanted, use a separate template/state-machine overlay; do not add a timer that invokes an LLM for every sleeping NPC. |
| Eating | A canonical `eating` activity lease and end wake. | Start the meal with the normal activity choice, then use its end timer. During the meal, routine messages should normally be `QUEUE_NEXT`/`DEFER`; reserve attention decisions for direct address or urgent events. Hunger can be a deterministic state machine rather than another model call. |
| Class | `studying` is a canonical category; Taskman categories are configurable, and the world has classroom locations. | Represent class as a study/class lease with an end timer, or add a small timetable extension if fixed class times are required. The perception rubric treats lines in the class chat as part of the activity, not automatically as an interruption. |
| Walking or train travel | `traveling` leases, map connections with arbitrary `by` modes (including `bike` and `monorail` in tests), route durations, and a separate arrival schedule for walk-over trips. | Model a train as a map connection with a chosen mode/duration; no special train scheduler is needed. A trip that is the activity wakes at its end; a walk-over arrival settles without an extra check-in. Queue routine travel chatter and use attention routing only for a consequential event. |
| Chatting with other characters during an activity | Messaging/huddles, perception coalescing, brain slots, and `attention_allocation` (`STEER`, `QUEUE_NEXT`, `DEFER`, `IGNORE`) already exist. The brain channel is internal ingress only and has **no automatic outbound delivery**; visible speech must use the explicit messaging path such as `send_message`. | Use deterministic location/activity events to enqueue possible encounters, then let perception decide whether to interrupt, finish first, defer, or ignore. Do not synthesize outbound dialogue from the brain channel alone. Start with routine `QUEUE_NEXT`/`DEFER`; escalate only direct/urgent social events. |

The existing yes/no-like mechanism is a categorical **Jev SystemOne** decision, not an ordinary generative yes/no chat call. Its routes are OpenRouter, TypeSafe, OpenRP, or a custom provider exposing `/systemone`; a generic local Ollama/LM Studio chat endpoint must not be assumed to support that API. If the decision runtime is unavailable, Kazusa's fallback is `QUEUE_NEXT` (or `DEFER` for group chat), never an automatic `STEER`. That is a safe default for a local-first prototype. The direct decision path has deadlines and a failure breaker, but no live provider route was tested here.

## Local-first authority and an owned cloud fallback

Local inference and an owned Google fallback can coexist without creating a second authority. Keep **one Kazusa world and one state store**. Select a local OpenAI-compatible provider first; use Google only as an explicitly selected fallback for the same world when local inference is unavailable or a policy chooses it. Kazusa's custom-provider catalog is OpenAI-compatible, but a direct Google/Gemini integration and its exact route were not established in the searched source, so endpoint compatibility must be verified before claiming support.

Use one owned Google AI Studio project/key, stored outside Git, and verify the exact model, project, tier, and live limits before use. Google limits are project/model/tier-specific; a generic free-tier number is not a capacity guarantee. Keep a fallback route sticky per character/session, honor timeouts and `Retry-After`, and make retries idempotent. Never replay a partially generated tool call on another credential, because that can duplicate a world mutation. This design does not include key pooling, account clustering, VPN/IP hopping, or quota/detection evasion.

## Measurement plan for the trigger overlay

1. Start with timer-only routine activities and deterministic background NPCs; measure the initial activity choice separately from later timer events.
2. Add one explicit social-event path with idempotency keys, perception coalescing, brain-slot admission, and `send_message`; do not enable automatic outbound brain replies.
3. Add Jev only for ambiguous attention decisions. Record `automatic`/`model`/`fallback`, route, calls, input/output tokens, wall latency, fallback reason, and world commits.
4. Measure a simulated day before increasing the cast or changing the 16-brain default. Keep `maxContextTokens` (64K default, 16K minimum) and the separate 6K chat-tail allowance distinct from any new total-context budget.

## Smallest sensible prototype sequence

1. Provision the documented Node runtime and exact Kazusa dependencies in an environment you control; rerun the targeted tests and main-plugin typecheck against the locked OpenClaw build. The partial results above are not a substitute for that gate.
2. Start one central world with a small active LLM cast and deterministic background NPCs. Use local inference first.
3. Reuse activity leases and arrival timers for routine sleep, meals, class, and travel. Add only an explicit social/attention overlay with tests for coalescing, idempotency, paused clocks, and explicit outbound speech.
4. Add a thin provider adapter with timeouts, explicit output/token budgets, and a mocked cloud-fallback test. Do not build a credential pool or a new router for evasion.
5. Add the interaction clock policy only with tests for restoration after completion/failure and protection against request bursts.
6. Measure actual calls/minute, input/output tokens, latency, memory, and concurrency before increasing the cast or changing the 16-brain default.
7. Add signed approval/audit records for sensitive interactions if needed. Revisit replicated consensus only if multiple independent operators require shared authority.

## Free-tier planning numbers are estimates, not capacity

The earlier audit's supplied assumptions give 7,750 calls/day × 19K tokens = **147.25M tokens/day**, **5.38 calls/minute**, and about **102,083 input tokens/minute** when evenly spread. These are planning estimates, not measured provider capacity or a safe quota multiplier. The proposed 50-key arrangement is not a validated free-tier plan.

## Bottom line

**Proceed with the small central-world/local-inference prototype after exact runtime setup. Use existing simulation-time leases and arrival timers for routine activities; add categorical attention decisions only for ambiguous social or urgent events. Treat an owned cloud fallback as optional and provider-specific. The large-cast claim, true ≤6K total-context policy, and decentralized authority remain unvalidated and deferred.**

See the earlier [fork/authority comparison](kazusa-local-first-authority-2026-12-24.md) and [repository/provider audit](kazusa-town-2026-12-24.md).
