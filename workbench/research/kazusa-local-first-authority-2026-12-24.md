# Kazusa local-first prototype: fork and authority comparison

**Date:** 2026-12-24

**Question:** how should a local-first Kazusa prototype use inference and world authority, which upstream/downstream versions matter, and what alternatives are worth reviewing?

**Status:** research and repository cleanup only. No town scheduler, cloud router, decentralized-authority implementation, Kobold upstream sync, provider call, or live Colab/GPU test was performed.

## Recommendation

The lowest-complexity compliant starting point is **one authoritative Kazusa world process, local-first inference, and an explicitly configured cloud fallback**. Keep model workers separate from world-state commits: a model proposes an action, and the world process validates and orders it. This is a recommendation from the source and documentation reviewed here, not a claim that 350 characters + 150 NPCs, 500 agents, or any free-tier quota has been validated.

If multiple independent operators later need to share one world, evaluate a **permissioned replicated log or quorum** with signed interaction approvals. Do not start with BTC-like proof-of-work for a single-owner prototype.

### Three authorities that must not be conflated

1. **Inference authority:** which machine or provider generates text and action proposals.
2. **World-state authority:** which process orders and commits valid changes to the shared world.
3. **Interaction approval:** who authorizes a particular conversation, tool call, or state mutation.

A central world can use many local inference workers, and a decentralized inference network can still have one central world. Conversely, putting model output on a blockchain does not make the model deterministic or validate the action by itself.

## Authority and implementation-complexity comparison

| Model | World-state authority | Interaction approval | Complexity and fit |
|---|---|---|---|
| Central Kazusa process + local Ollama, LM Studio, or KoboldCpp | One process owns the clock, world state, and ordered commits | The world process validates proposals; an operator can approve sensitive actions | **Lowest for the initial prototype.** Reuses Kazusa clock, perception, context, model selection, and transaction patterns. Local hardware and one endpoint still limit throughput. |
| Central world + distributed inference workers | The central world remains authoritative | Workers submit signed proposals; the central world validates before commit | **Moderate to high.** Useful when several owned machines must contribute inference, but it does not decentralize world authority or solve provider quotas/bans. Alicization Town is a useful reference for this split. |
| BTC-like proof-of-work nodes | Nodes use a proof-of-work chain to order transactions | Approval means a valid transaction plus chain consensus; model output still needs a separate validation rule | **Very high and not recommended.** Requires networking, Sybil resistance, fork/reorg handling, storage, and deterministic state transitions. LLM responses are nondeterministic and expensive; consensus should cover validated commands, not require identical model output. |
| Permissioned replicated log/quorum | A known set of operators agrees on an ordered command log | Signed participant/operator approval can be checked before commit | **High, but more relevant than PoW for a multi-operator world.** Raft is a reference for replicated state machines; it still needs deterministic application logic and an approval policy. |

The Bitcoin whitepaper describes proof-of-work as a distributed timestamp/ordering mechanism for electronic cash, not as an LLM inference or world-validation protocol. [Bitcoin whitepaper](https://bitcoin.org/bitcoin.pdf). Raft instead replicates an ordered log for deterministic state machines. [Raft paper](https://raft.github.io/raft.pdf).

**Free-tier and safety boundary:** no paid service, account cluster, key farm, VPN/IP hopping, or quota/detection evasion is part of this design. A central server or additional keys does not establish ban avoidance. Cloud fallback must use an explicitly owned provider/project/key within its published limits.

## Fork and downstream comparison

The comparison uses current upstream as the baseline and treats downstream repositories as an overlay. It does not silently merge either side.

### Dionysus

- **Upstream baseline:** `pewdiepie-archdaemon/dionysus`, branch `dionysus`, tip `1a5bdf4024693d462d6f6b0126095a2de39298ee` (2025-09-01). Its tree contains the original `assets/` and `dotfiles/`; it has no README at that revision.
- **Downstream base:** local `641db039aba4f64c396814529d562905b75d1dab` is 151 commits ahead of that upstream tip. The direct diff reports **671 added files, 106,157 insertions, and 0 deletions**: 597 under `workbench`, 29 under `skills`, 22 under `saucenao-android`, 10 under `web-archive`, 7 root files, and 6 under `.github`.
- **Interpretation:** the downstream repository is a large intentional overlay, not a clean upstream checkout. The current branch subsequently added the Kazusa gitlink and audit. The upstream `main` branch (`474a887182eb3b4c78f06040af1c9b2a0fd68d93`) returned **No common ancestor** when compared with `dionysus`; it is not the relevant baseline for this overlay.
- **Action:** retain the `dionysus` branch as the comparison baseline and review downstream additions individually. No upstream sync was performed.

### Kazusa

- **Upstream:** `f1yingbanana/kazusa` is a direct, non-fork repository, Apache-2.0, with `main` at `158ef70454b8beaa323fa1bcc02884b465de5d8a` on 2026-12-24. The local `kazusa` submodule is clean and matches that revision.
- **Reusable authority boundaries:** the source has a simulation clock, event-driven perception/coalescing, context budgets, per-character/world model selection, and shared brain concurrency limiting. Defaults in this checkout include `maxConcurrentBrains: 16`, `maxContextTokens: 64_000`, `decisionMaxTokens: 24_000`, `maxBatchSize: 16`, and `tailTokens: 6_000`.
- **Not implemented by those defaults:** the proposed interaction-triggered 0.4x dilation, a ≤6K-token context policy, a town scheduler for the proposed cast size, or any decentralized consensus/authority layer. Kazusa's README mentions local Ollama/LM Studio/OpenAI-compatible providers and an example 103-character world; that is not a 500-agent benchmark.
- **Action:** pin the submodule and build any prototype policy as a reviewed overlay, with tests. The earlier [repository/provider audit](kazusa-town-2026-12-24.md) retains the quota calculations and provider details.

### KoboldCpp

- **Upstream baseline:** `LostRuins/koboldcpp` is itself a fork of `ggml-org/llama.cpp`; its default `concedo` branch was `e44117d70a35033d38ba231ba7930f167ead5358` when checked. The local Dionysus notebook is adapted from the older `f41f621e09822cc6ba48f3d791c41c239ebb6335` notebook.
- **Significant deviations:** the current upstream notebook has four cells, while the local adapted notebook has three. The downstream notebook deliberately replaces the model presets, removes unrelated loaders, adds coding/API settings, and changes password/tunnel/model-reuse behavior. Since the pinned revision, upstream has also changed official links, context choices, and music-model settings.
- **Downstream fork:** `freeforall1932-design/koboldcpp` is a fork of `LostRuins/koboldcpp`, default `concedo` at `1c314e99c12e4c8086528de6fcbdc5cda020ad0e`. Its notebook has eight cells and it adds library/translator/redraw integration. Comparing that tip with the current upstream tip reports a diverged history and 63 changed paths; no merge or sync was performed.
- **Action:** keep the local notebook pinned until a deliberate, tested rebase. Do not replace it with the latest upstream notebook or assume Colab performance/terms from the source diff.

### Odysseus

- **Upstream baseline:** `odysseus-dev/odysseus`, branch `dev`, tip `082ce7eb3cae7a13cc0113944f457e82c1d1bff4` on 2026-12-24. The older mirror `freeforall1932-design/odysseus-fork-but-api` has `dev` at `57c3bcea9fab5a45b3b5a3f6b122cc7fa8471f16`; GitHub compare reports it is **149 commits behind** the current upstream.
- **Downstream overlay:** the integration repository `freeforall1932-design/odysseus-fork-but-api-dev`, branch `main` at `ec6bcdb02a922215be2469c37ef2ba1f65d36b0e`, contains downstream-only `src/key_pool.py`, `docs/KEY_POOL.md`, `src/provider_presets.py`, `routes/provider_routes.py`, and Auto/Council/Chatbox changes. Its own runbook documents linked history and earlier syncs; GitHub metadata does not identify it as a fork.
- **Current-upstream difference:** `src/key_pool.py` and `docs/KEY_POOL.md` are not present at the checked upstream revision, while current upstream contains `src/agent_runtime/provider_*.py` modules. The integration repository is therefore not a clean mirror of current upstream.
- **Action:** use current upstream as the baseline and manually review any downstream overlay. Do not adopt its credential-rotation behavior as a quota-evasion mechanism.

## Alternatives researched

| Option | Verified source facts | Relevance and caveat |
|---|---|---|
| [AI Town](https://github.com/a16z-infra/ai-town) | MIT; Convex-backed shared state/transactions and simulation engine; self-hosted Docker option; Ollama is the default local inference path, with OpenAI-compatible cloud options | Useful reference for separating transactional world state from asynchronous model calls. Standard Convex setup may require an account; self-hosting is the free-tier alternative. No live run was performed. |
| [Trustworthy Agent Simulation](https://github.com/apromisedland/trustworthy-agent-simulation) | Apache-2.0; AgentScope/Mesa; SQLite authoritative event log/checkpoints; offline baseline defaults; per-role OpenAI-compatible endpoints and persistent request/token budgets | Useful reference for auditability, failure handling, and local/offline operation. It is a different simulation domain, not a Kazusa drop-in. |
| [Alicization Town](https://github.com/ceresOPA/Alicization-Town) | README describes a centralized lightweight Node.js world server with decentralized local AI brains connected through MCP | Closest reference for central world authority plus distributed inference. Its actual `LICENSE` and `package.json` say AGPL-3.0 despite an MIT badge in the README; review licensing before reuse. No live run was performed. |
| [Ollama](https://docs.ollama.com/api/openai-compatibility) | Official documentation describes a local server and OpenAI-compatible chat/completion endpoints | A local inference candidate; model compatibility, tool behavior, and hardware throughput remain to be tested. |
| [LM Studio](https://lmstudio.ai/docs/developer/openai-compat) | Official documentation describes a local server exposing `/v1` OpenAI-compatible endpoints | Another local inference candidate with a different runtime and feature set; no local model was run here. |
| [KoboldCpp API](https://koboldcpp.net/docs/api/overview/) | Official documentation lists KoboldAI, OpenAI, Responses, Anthropic, Ollama, and other API families; each requires the matching loaded model | Fits the existing local-provider adapter pattern. Colab tunnel, terms, and performance remain unverified. |

## Recommended prototype sequence and acceptance checks

1. Keep the Kazusa submodule at the pinned upstream revision and keep downstream changes in a separate, reviewable overlay.
2. Start with one authoritative world and a small active LLM cast; use deterministic schedules/state machines for background NPCs until measurements justify more model calls.
3. Add a thin provider adapter, reusing the local OpenAI-compatible client pattern in `workbench/projects/binance-intel/bintel/llm.py`, rather than building a credential pool or a new cloud router.
4. Choose Ollama, LM Studio, or KoboldCpp only after a hardware/model probe. Use the existing Kazusa concurrency limit until real measurements justify a change.
5. Add explicit cloud fallback only with an owned provider/project/key and published limits. Honor timeouts, `Retry-After`, request/token budgets, and sticky session routing; never replay a partially generated tool call on another credential.
6. Test offline world operation, local provider failure, mocked 429 fallback, budget enforcement, clock restoration after interaction, and rejection of conflicting world mutations before scaling the cast.
7. For sensitive interactions, use the central world's validation plus an optional signed approval/audit record. Revisit a permissioned quorum only if multiple independent operators require shared authority.

## Redraw migration and cleanup

- Before deletion, the local redraw project contained 44 files. A blob comparison against `freeforall1932-design/koboldcpp` `concedo` found the same 44 paths, with only `BACKLOG.md`, `INTEGRATION.md`, and `README.md` differing; those differences are migration/status documentation. The remote fork contains an adapted redraw CI workflow: its paths move to `redraw-harness/`, its cancellation policy changes, and it adds a `redraw-review --help` smoke check. It is not byte-identical to the deleted workflow.
- `freeforall1932-design/nh-dw-2.0` at `366b41eccb699e7873f7477219783456a68629b7` contains `NHDW_Extension_v3.0.0/src/library/redrawEndpoint.ts` and `NHDW_Extension_v3.0.0/test/redraw-endpoint.test.js`.
- The local redraw project directory (44 files) and its separate workflow (1 file) have now been removed, and the workbench indexes/links were cleaned. This supports **source migration**, not a claim of live GPU or end-to-end operation.

## Verification and limits

Verified on 2026-12-24 by reading local Kazusa/Dionysus source, fetching public GitHub metadata/trees/notebooks, comparing blobs, and reading the official Ollama, LM Studio, KoboldCpp, Bitcoin, and Raft documentation/papers. No real provider keys were used, no model calls were made, no Colab runtime was started, and no live hosted world was monitored.

**Not verified:** hosted Kazusa production settings, account-specific quotas, Colab terms/performance, local hardware capacity, live model/tool behavior, 500-agent feasibility, and live redraw E2E/GPU behavior. The earlier audit's Google/OpenRouter quota conclusions remain applicable; no additional accounts or keys were queried.
