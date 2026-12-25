# Kazusa 500-agent town: repository and free-tier audit

**Date:** 2026-12-24
**Question:** what useful code already exists in Dionysus, which upstream should be used, and can the proposed 350-character + 150-NPC world run on free tiers without unsafe account/key pooling?

## Verdict

A central authoritative world is sensible, but the proposed **50 keys across five accounts/projects is not a safe or reliable free-tier plan**. I cannot help build quota-evasion, account-clustering, or ban-evasion infrastructure. The useful engineering path is a single authoritative Kazusa world, a small active cast, deterministic background NPCs, bounded contexts, and providers used within their published limits.

The proposed volume is also not supported by the supplied quota assumptions. At 7,750 brain calls/day and 19K tokens/call, the average is **147.25M tokens/day**, **5.38 calls/minute**, and **102,083 input tokens/minute** if traffic is evenly spread. Google and OpenRouter limits are model-, project-, account-, and provider-specific; the brief's generic free-tier numbers must not be used as a capacity guarantee.

## Repository findings

### Directly relevant

- **Kazusa** is present as the `workbench/projects/kazusa/upstream/` submodule. It is Apache-2.0, is **not a GitHub fork**, and its local `main` was fetched and confirmed equal to upstream `main` at `158ef70454b8beaa323fa1bcc02884b465de5d8a` on 2026-12-24. No update was needed.
- Kazusa already has a central simulation clock with `setSpeed`, `advance`, pause/hold, and simulation-aware waits in `workbench/projects/kazusa/upstream/apps/kazusa/plugins/kazusa/src/clock/clock.ts`.
- Kazusa already has event-driven stimulus admission and coalescing in `workbench/projects/kazusa/upstream/apps/kazusa/plugins/kazusa/src/perception/`, plus per-run limits for model calls, tool calls, and thinking time in `run-limits.ts`.
- Kazusa already has a shared brain concurrency limiter. `PERCEPTION_CONFIG.maxConcurrentBrains` defaults to **16** in this checkout (`perception/types.ts`), not 16–24 as a universal value.
- Kazusa already has context assembly budgets, memory retrieval, chat tails, and per-character/world model selection. It does **not** automatically implement the brief's interaction-triggered 0.4x time dilation or a ≤6K-token context policy.
- The local **Kobold CLI** notebook is an adaptation of `LostRuins/koboldcpp` `concedo` at `f41f621e09822cc6ba48f3d791c41c239ebb6335`. The latest `LostRuins/koboldcpp` `concedo` tip checked was `e44117d70a35033d38ba231ba7930f167ead5358`; the notebook has not been rebased because the parent `ggml-org/llama.cpp` is not a drop-in replacement for this notebook/API behavior. Colab GPU, tunnel, and API use remain unverified.
- The migrated **Odysseus API model team kit** is relevant as a reference for provider routing, but its key-pool implementation is downstream-only. `src/key_pool.py` and `docs/KEY_POOL.md` are absent from `odysseus-dev/odysseus`; the true upstream is AGPL-3.0. Your repo's historical audit also warns that the old kit's unpinned installers and key handling must not be used with real keys before its safety queue is fixed.

### Reusable but not a drop-in solution

- `workbench/projects/binance-intel/bintel/llm.py` is a small OpenAI-compatible client for local KoboldCpp/Ollama/LM Studio endpoints. It is useful as an adapter pattern, not a concurrent world scheduler or quota router.
- The former local redraw harness was migrated to the KoboldCpp and NHDW repositories and removed from this checkout. Its sequential batch scheduler is not a reusable Kazusa scheduler; see the [local-first authority comparison](kazusa-local-first-authority-2026-12-24.md).
- `workbench/projects/foreign-dub-foundation/prototype/app/providers/` contains provider and quota-error handling patterns, but it is subtitle-specific and its Gemini provider is still gated/mock.

## Provider facts that change the plan

1. **Google:** the official documentation says Gemini rate limits are applied **per project, not per API key**, and vary by model and usage tier. The generic `15–30 RPM / 16K TPM / 1,500 RPD` figures in the brief are not a valid universal free-tier specification. Check the actual model and project in AI Studio. [Google rate limits](https://ai.google.dev/gemini-api/docs/rate-limits)
2. **OpenRouter:** the official limits page explicitly says that making additional accounts or API keys will not affect its rate limits because capacity is governed globally. Its free-model daily allowance is also account-based, not a reason to build a key farm. [OpenRouter limits](https://openrouter.ai/docs/api_reference/limits)
3. **Observed model route:** Kazusa's own tests refer to `openrp/venice/google-gemma-4-31b-it`. Therefore, a Google AI Studio quota does not automatically apply to the hosted OpenRP/OpenRouter route seen in the screenshot. The actual provider and model must be verified before doing quota math.
4. **Time dilation:** Kazusa's `Clock.setSpeed(0.4)` slows simulated time; it does not cap provider requests per real minute. A burst can still exceed RPM/TPM. Measure real requests and tokens, and use a provider-aware scheduler rather than assuming dilation solves quota.
5. **Context reduction:** reducing a call from 19K to 6K tokens reduces token volume by about **3.17x**, but does not reduce RPM or RPD and does not eliminate multiple model/tool calls per brain turn.

## Safe architecture to evaluate

1. Keep **one authoritative Kazusa process/world**. A second central server is unnecessary until a concrete distributed-state requirement appears.
2. Keep only a small number of characters on-stage. Background NPCs should use deterministic schedules/state machines and become LLM-driven only when directly engaged.
3. Use Kazusa's existing clock, perception gate, coalescing, and run limits. Add interaction-triggered speed changes only as a reviewed policy with restoration on turn completion and a maximum concurrent-request budget.
4. Use a local Ollama/KoboldCpp/LM Studio endpoint on the central machine when hardware permits, or one explicitly owned cloud project/key within its actual published limits. Do not pool credentials to circumvent quota or detection controls.
5. If multiple explicitly authorized providers are needed, use sticky routing per character/session and honor `Retry-After` and provider reset headers. Never replay a partially generated tool call on another credential; that can duplicate world mutations.
6. Keep logical world zones for scheduling, but do not use separate accounts/projects as a quota partition. Overflow is allowed only inside an authorized provider pool.
7. Keep keys in environment variables or a secret manager, never in Git; do not hop keys across IPs or use VPN rotation to disguise origin.

## Checklist disposition

| Brief item | Status in this repo | Next safe action |
|---|---|---|
| Event-driven scheduler + 0.4x dilation | Clock and event gate exist; automatic interaction dilation is missing | Design a small policy with tests; do not change global speed blindly |
| Compress context to ≤6K | Existing budgets exist; target policy is not implemented | Measure current assembly, then tune character/world context settings |
| Sticky key-pool router with 429 retry | Odysseus has downstream reference code, but adopting it for quota evasion is rejected | Build only compliant provider backoff/health handling if requested |
| Partition pools by world zones | No such pool architecture exists | Use logical zones; do not create account clusters |
| Split NPCs and characters into model pools | Per-character model selection exists; background rule-based NPCs are not implemented | Use smaller/local models for background NPCs after a live benchmark |
| Cap projects at 10–20 instead of 1,200 | Not a solution to the underlying quota/ToS problem | Do not implement the multi-account plan |
| Raise `maxConcurrentBrains` to match proxy ceiling | Default is 16; no verified provider/proxy ceiling exists | Keep 16 until real measurements justify a change |

## Verification and limits

Verified by reading the local source, fetching Kazusa `main`, querying public GitHub repository metadata, and reading official Google/OpenRouter documentation on 2026-12-24. No real provider keys were used, no model calls were made, no Colab runtime was started, and no live hosted world was monitored.

**Not verifiable here:** the exact hosted Kazusa production commit/settings, actual per-model quotas for the owner's projects, provider pricing for `google-gemma-4-31b-it`, Colab terms for always-on API/tunnel use, hardware capacity for 500 agents, and live concurrency/cost under a real world.

**Next concrete action:** choose between a local-first Kazusa prototype and a compliant cloud-provider design; the multi-account/key-pool checklist should not be implemented as written.
