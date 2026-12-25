# litellm-gateway — Oracle A1 LiteLLM + Postgres + split Redis deployment

Staging folder for a Google Drive idea: **`Oracle A1 LiteLLM + Redis + Postgres
Configuration (v2).md`** — a pinned, audited LiteLLM proxy deployment
(`ghcr.io/berriai/litellm-database:v1.108.35`) on an Oracle Cloud
`VM.Standard.A1.Flex` (2 ARM OCPUs / 12 GB RAM), with PostgreSQL for virtual
keys/budgets and **split Redis** (cache vs. rate-limit state), plus two virtual
keys (customer-service + 400-entity NPC simulation) and cross-provider fallback.

## Why a new folder (not an existing dionysus project)

Dionysus' closest LLM-serving companion is `kobold-cli` (KoboldCpp on Colab as a
pooled endpoint), but that is an inference endpoint, not a production API
**gateway** with Postgres-backed virtual keys, budgets, and rate-limit state.
The handoff report (`workbench/research/cloud-video-llm-gateway-handoff-2026-12-25.md`)
explicitly says to **deploy `oracle_a1_litellm_redis_config_v2.md`** for the
owner's AI team / customer-service backend / 400-entity NPC world simulation.

That AI-team gateway work is the domain of the **Odysseus "API model team kit"**,
which was already migrated **out** of Dionysus to
`freeforall1932-design/odysseus-fork-but-api-dev`. So the gateway config is a
**new staging folder**, pending migration to odysseus.

## Migration target (later, owner-directed)

**`freeforall1932-design/odysseus-fork-but-api-dev`** — the API team kit /
gateway home. It already ships `docs/LITELLM_PIN_RESEARCH.md` (a LiteLLM
version audit), `docs/KEY_POOL.md`, and a generated LiteLLM router config at
`config/hermes_models.yaml` that uses the same `LITELLM_MASTER_KEY` pattern.

Two things to settle during that migration, detailed in
[MIGRATION.md](MIGRATION.md):

1. **The pin.** This config pins `v1.108.35`; Odysseus enforces a floor of
   `1.100.4` and tests against `1.113.4`. Bump to the tested version or
   extend the advisory audit to cover the pinned tag.
2. **The isolation.** Odysseus runs LiteLLM inside its own compose with its
   own pacer and NVIDIA NIM / OpenRouter key pool. This config is a separate
   deployment on Gemini / OpenAI keys for different workloads. Decide
   explicitly: replace, front, or run beside — and do not merge it into the
   generated `config/hermes_models.yaml`.

## Status

Staged only. No deployment, no Oracle VM, no keys in this sandbox.
