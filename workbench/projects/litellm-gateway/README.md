# litellm-gateway — Oracle A1 LiteLLM + Postgres + split Redis deployment

> **What this folder is for:** the deployable LiteLLM gateway described by
> **`Oracle A1 LiteLLM + Redis + Postgres Configuration (v2).md`** — a pinned,
> audited LiteLLM proxy deployment (`ghcr.io/berriai/litellm-database:v1.108.35`)
> on an Oracle Cloud `VM.Standard.A1.Flex` (2 ARM OCPUs / 12 GB RAM), with
> PostgreSQL for virtual keys/budgets and **split Redis** (cache vs. rate-limit
> state), plus two virtual keys (customer-service + 400-entity NPC simulation)
> and cross-provider fallback.
>
> **Status (2026-12-25):** the deploy bundle and a constraint linter are built
> and tested here. `deploy/` holds the three files the VM needs; `tools/` holds
> a linter that checks the bundle against every hard rule in the source
> documents; `tests/` holds 43 tests, all passing offline. **Not deployed** —
> no Oracle VM, no Docker daemon, no provider keys, no LiteLLM process has run.

## Open this when

- Deploying or reviewing the LiteLLM gateway itself
- Deciding the image pin, the Redis split, the virtual-key tiers, or the budgets
- Checking a change to `deploy/` against the owner's constraints
- Settling the Odysseus boundary described in [MIGRATION.md](MIGRATION.md)

## Skip when

- Any other project; and do not treat a clean linter run as a deployment —
  the linter checks the *shape and the rules*, never that the stack runs

## The deploy bundle

`deploy/` is what goes on the VM. The three files are byte-identical to the
fenced blocks in the source Markdown:

| File | What it is |
|---|---|
| `deploy/docker-compose.yml` | Postgres, split Redis, and the LiteLLM proxy, all ports bound to `127.0.0.1` |
| `deploy/litellm_config.yaml` | model list, router settings with `enforce_model_rate_limits`, Redis-backed cache, database URL |
| `deploy/.env.example` | the environment template, placeholders only — **never commit a real `.env`** |
| `deploy/virtual_keys.json` | the two virtual-key tiers, extracted from the source document's `/key/generate` payloads |

To deploy, copy `deploy/` to the VM, `cp .env.example .env`, fill in real
secrets, and `docker compose up -d`.

## The constraint linter

The source documents state hard rules — never a floating image tag, the two
Redis instances split by eviction policy, Postgres mandatory for virtual keys,
`enforce_model_rate_limits` on, a fallback on a *different* provider, and the
combined virtual-key RPM inside the shared Gemini tier. Those rules are now
code, so a bad edit is caught before a VM is involved.

```sh
cd workbench/projects/litellm-gateway
python3 tools/lint_gateway.py            # the shipped bundle: 0 errors
python3 tools/lint_gateway.py --json     # machine-readable
```

Exit status is 1 when any error is found. Warnings are advisory — they are
the "check this before you deploy" list, not failures. The linter is offline:
it parses files and applies rules, and never reaches a network, a Docker
daemon or a provider API.

The rules it enforces, and where each comes from:

| Rule | Source |
|---|---|
| no `:latest` / `:main-latest` / `:main-stable`; exact version pin | source §1, §4; handoff constraints §1 |
| every published port bound to `127.0.0.1` | source §4 |
| `redis-cache` uses `allkeys-lru`, `redis-state` uses `noeviction` + `appendonly` | source §1, §4 |
| Postgres required, `database_url` set, `LITELLM_SALT_KEY` present | source §1, §3, §5 |
| container memory limits stay inside the 12 GB host budget | source §4 |
| `enforce_model_rate_limits` present | source §1, §5 |
| fallback is a **different provider**, never a Google-hosted OpenRouter mirror | handoff constraints §1 |
| retired Gemini slugs rejected (`gemini-2.5-flash` and older) | source §1 |
| combined Gemini-backed virtual-key RPM ≤ the shared 60 RPM tier | source §6 |
| every `${VAR}` in the compose file is defined in `.env.example` | source §3 |
| `.env.example` carries placeholders, never a real secret | source §3 |

## The YAML reader

`workbench/projects/litellm-gateway/tools/gateway_yaml.py` is a small standard-library YAML reader, because the
workbench gate installs no third-party packages and the linter must run
there. It reads the subset the bundle uses — block mappings and sequences,
inline flow sequences, comments, quoted scalars — and raises on anything it
does not support (anchors, aliases, tags, block scalars, multi-document
streams) rather than guessing.

`tests/test_gateway_yaml.py` proves it agrees with PyYAML on both real deploy
files when PyYAML happens to be installed, so the no-dependency constraint
costs no accuracy.

## Tests

```sh
cd workbench/projects/litellm-gateway
python3 -m unittest discover -s tests -q
```

43 tests: the reader's behaviour on fixtures, the shipped bundle passing every
rule, and — for each rule — a negative test that breaks it and asserts the
expected finding. A linter that cannot fail is not a linter, so every check
has a test proving it fires.

These run in the `skills-gate` CI workflow.

## Why a new folder (not an existing dionysus project)

Dionysus' closest LLM-serving companion is `kobold-cli` (KoboldCpp on Colab as a
pooled endpoint), but that is an inference endpoint, not a production API
**gateway** with Postgres-backed virtual keys, budgets, and rate-limit state.
The handoff report (`workbench/research/cloud-video-llm-gateway-handoff-2026-12-25.md`)
explicitly says to **deploy the Oracle A1 LiteLLM config** for the owner's AI
team / customer-service backend / 400-entity NPC world simulation.

That AI-team gateway work is the domain of the **Odysseus "API model team kit"**,
which was already migrated **out** of Dionysus to
`freeforall1932-design/odysseus-fork-but-api-dev`. So the gateway config is a
**new folder here**, with the migration to Odysseus pending and owner-directed.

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

## Not verifiable here

- **No deployment ran.** No Oracle VM, no Docker daemon, no `docker compose
  up`, no LiteLLM process, no `/health/readiness` response, no `/key/generate`.
- **No provider call.** No Gemini or OpenAI request, no quota check, no
  billing check. The RPM arithmetic is checked against the *declared* tier in
  the source document, not a live quota.
- **Vendor facts are dated.** The `v1.108.35` pin, the 21 Oct 2026 incident
  scope, the `gemini-2.5-flash` deprecation date and the model slugs all need
  re-checking on the deploy date. The linter checks the *config* against them,
  not the facts themselves.
- **`cosign` signature verification was not performed.** The linter warns that
  images are pinned by tag rather than digest; it cannot verify a signature.
- **The Oracle Always Free specs were not re-checked.** 2 OCPU / 12 GB / 200 GB
  is the documented figure in the source document.
