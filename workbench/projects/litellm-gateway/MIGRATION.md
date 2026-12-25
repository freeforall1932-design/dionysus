# Migration — litellm-gateway

Staged in Dionysus at `workbench/projects/litellm-gateway/` for later
migration.

> **Status 2026-12-25: the change for `odysseus-fork-but-api-dev` is now written and
> verified** — see `workbench/projects/litellm-gateway/Oracle A1 LiteLLM + Redis + Postgres Configuration (v2)/` for the ready-to-apply
> patch, the apply steps, and the issue opened on the target repo. The branch could not
> be pushed from this sandbox (the GitHub App installation has `contents:write` on
> `dionysus` only).

## Source (Google Drive)

- File: `Oracle A1 LiteLLM + Redis + Postgres Configuration (v2).md`
- Drive ID: `1U2m4I9nb-ylhjHJiERtkV5b3R-T1Pwwd` (size 9626 bytes)
- Staged copy is byte-identical (verified by size).

## Proposed destination

**`freeforall1932-design/odysseus-fork-but-api-dev`** — the "Odysseus API model
team kit" / AI-team gateway home. The consolidated handoff report
(`workbench/research/cloud-video-llm-gateway-handoff-2026-12-25.md`) names this
exact config as the thing to deploy for the customer-service backend and the
400-entity NPC/world simulation, and the Odysseus repo is already the home of
the gateway stack this config joins.

Landing spots inside that repo, surveyed 2026-12-25:

| Path in Odysseus | Why it is the right neighbour |
|---|---|
| `docs/LITELLM_PIN_RESEARCH.md` | already a LiteLLM version audit — the natural place for this config's pin rationale |
| `docs/KEY_POOL.md` | the key-pool doc; this config adds two more virtual keys |
| `config/hermes_models.yaml` | generated LiteLLM router config, same `LITELLM_MASTER_KEY` pattern (see the caveat below) |
| `planning/Odysseus API model team kit/` | where the migrated AI-team kit docs live |
| `docker-compose.yml`, `docker/gpu.*.yml` | existing compose layer this would sit beside |

## The pin conflict to resolve before deploying

The Drive config pins the image `ghcr.io/berriai/litellm-database:v1.108.35`.
Odysseus' own `docs/LITELLM_PIN_RESEARCH.md` (checked 2026-12-14) concludes:

- `LITELLM_MIN_SAFE_VERSION = "1.100.4"` is the branch's enforced floor —
  the oldest version with **0** open advisories.
- `1.113.4` (current latest) is the **tested/target** version; the branch's
  e2e suite and local `.venv` run on it.
- `1.82.7`/`1.82.8` are the compromised March 2026 PyPI releases and must
  never resolve.

So `v1.108.35` is **above the enforced safe floor but below the tested
version**. It is not a known-bad pin, but it is also not the version Odysseus
CI exercises. Pick one deliberately: bump to `1.113.4` (tested), or keep
`1.108.35` and add it to the advisory audit
(`tests/test_litellm_pin_advisories.py`). The Drive doc also records a
**separate** supply-chain incident (Oct 21, 2026) that hit `v1.107.0`,
`latest`, `main-latest` and `main-stable` — note `v1.107.0` and
`v1.108.35` are adjacent tags, so verify the `cosign` signature on the exact
digest before pulling.

## The isolation caveat

Odysseus already runs LiteLLM **inside its own compose**, with a *generated*
`config/hermes_models.yaml` router config driven by `.env` and by
`src/hermes_models.py`, and its own pacer (`max_parallel_requests: 1`, per-key
rpm caps). This Drive config is a **separate, standalone** deployment with its
own Postgres, its own split Redis, and its own master key.

They also serve different key pools and different workloads:

| | Odysseus embedded LiteLLM | This Oracle A1 gateway |
|---|---|---|
| Providers | NVIDIA NIM, OpenRouter | Gemini, OpenAI |
| Workload | AI-team coding / council | customer-service backend, 400-entity NPC sim |
| Rate limiting | own pacer (`rpm 38` / `rpm 18`, `max_parallel_requests: 1`) | LiteLLM `enforce_model_rate_limits` + split Redis state |

So on migration, decide explicitly whether the Oracle A1 gateway **replaces**
the embedded one, **fronts** it, or **runs beside it**. Do not merge this
`litellm_config.yaml` into `config/hermes_models.yaml` — the latter is
machine-generated from `.env` and would be overwritten.

## What to carry

- `docker-compose.yml`, `litellm_config.yaml`, `.env` template (all embedded
  in the markdown).
- The two virtual-key generation snippets: customer-service-prod (protected
  priority) and npc-world-sim (strictly capped).
- The operational notes: a lightweight async worker queue upstream of LiteLLM
  for the 400-entity sim, and daily off-VM `pg_dump` backups.

## Pre-deploy checklist (from the handoff report)

1. Verify the `cosign` signature on the chosen `ghcr.io/berriai/litellm-database`
   tag/digest.
2. Confirm active OpenAI/Gemini model slugs (`gemini/gemini-3.5-flash-lite`,
   `openai/gpt-4.1-mini`); the earlier `gemini-2.5-flash` was deprecated
   Dec 1, 2026.
3. Back up `LITELLM_SALT_KEY` — losing it makes the encrypted Postgres
   credentials unreadable.

## Not verifiable here

No Oracle VM, no Docker, no real keys or quotas in this sandbox. The compose
file and config are staged as written; a real deploy must run the readiness
probe (`/health/readiness`) and create the virtual keys on the live host.
