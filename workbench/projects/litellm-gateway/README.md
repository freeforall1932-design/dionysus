# litellm-gateway — Oracle A1 LiteLLM + Postgres + split Redis deployment

> **What this folder is for:** the deployable LiteLLM gateway described by
> **`Oracle A1 LiteLLM + Redis + Postgres Configuration (v2).md`** — a pinned,
> audited LiteLLM proxy deployment (`ghcr.io/berriai/litellm-database:v1.108.35`)
> on an Oracle Cloud `VM.Standard.A1.Flex` (2 ARM OCPUs / 12 GB RAM), with
> PostgreSQL for virtual keys/budgets and **split Redis** (cache vs. rate-limit
> state), plus two virtual keys (customer-service + 400-entity NPC simulation)
> and cross-provider fallback.
>
> **Status (2026-12-29):** the deploy bundle, a constraint linter and a rotation
> build are built and tested here. `deploy/` holds the three files the VM needs
> plus the rotation plan and the config generated from it; `tools/` holds the
> linter and the rotation builder; `tests/` holds 134 tests offline (132 passed, 2 PyYAML-equivalence tests skipped), including digest-pinning tests.
> **Not deployed** — no Oracle VM, no Docker daemon, no provider keys, no LiteLLM
> process, no provider call has run here.

## Open this when

- Deploying or reviewing the LiteLLM gateway itself
- Deciding the image pin, the Redis split, the virtual-key tiers, or the budgets
- Checking a change to `deploy/` against the owner's constraints
- Changing which key or provider serves a model when one is rate-limited — the
  rotation plan, the generated config, the rpm/tpm budgets, or the deploy runbook
  in [docs/ROTATION.md](docs/ROTATION.md)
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

`deploy/` also holds `rotation_plan.json` and the config generated from it, which
are **this project's own** files rather than quotes from the source document —
see [Rotation](#rotation).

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
| a model's `api_key` is an `os.environ/NAME` reference, never a literal | source §3; handoff constraints §1 |
| the committed rotation config is exactly what the plan renders | this project (drift is the failure mode) |
| every step names at least one credential, and every name is an environment variable | this project (a plan must not carry a secret) |
| every lane with two steps has a fallback | this project (or the second provider is unreachable) |
| every rotation deployment declares `tpm`, and no key is asked for more rpm/tpm than its `limits` ceiling | this project (the provider answers 429) |
| `num_retries` reaches every key in the largest pool | this project (or rotation stops before the sibling key) |
| `drop_params: true` and a positive `request_timeout` | this project (400s and hangs) |

## Rotation

`deploy/rotation_plan.json` is the source of truth. Each lane names a public model
name, carries its rpm/tpm budget per key, and lists its steps in order; each step
names a provider, a model and a **pool of environment-variable names**.
`projects/litellm-gateway/tools/build_rotation.py` validates the plan and renders
`deploy/litellm_config.rotation.yaml`, which is committed and drift-checked, so the
deployable config can never quietly disagree with its plan.

**When a key hits its limit, the request keeps going.** Every key in a step is
rendered as its own deployment *under the same model name*, so LiteLLM treats them
as one group: a 429 is retried on a sibling key, the key that failed is benched for
`cooldown_time`, and only when the whole pool is out does the lane fall through to
its next provider. That is the same shape as the Odysseus/Hermes key pool
(`src/key_pool.py` in that repo), expressed as deployments and router settings
instead of a Python router.

| Rotation | Expressed by | What the router does |
|---|---|---|
| Key | several `keys` in one step | retries across the pool, benches the failing key, keeps the same model name answering |
| Provider | several steps in one lane | the fallback chain moves to the next provider once the pool is out or cooling down |

Budgets are declared, not discovered. Each lane carries `rpm` and `tpm` per key;
the `limits` block holds each provider's ceiling per credential. The builder
refuses a plan whose declared load on a single key would cross that ceiling, so an
over-quota config fails at build time instead of as a 429 in production, and at
runtime `enforce_model_rate_limits` makes the proxy answer 429 before the provider
call. `request_timeout` and `drop_params: true` cover the other common provider
errors (hangs, unsupported parameters); the gaps that remain — context window,
content policy, a credential missing at boot — are listed in
[docs/ROTATION.md](docs/ROTATION.md).

| File | What it is |
|---|---|
| `deploy/rotation_plan.json` | Policy + limits + lanes + key pools. Environment-variable names only, never keys |
| `projects/litellm-gateway/tools/build_rotation.py` | Validates the plan, renders the config, `--check` for drift |
| `deploy/litellm_config.rotation.yaml` | **Generated.** Committed for review; never hand-edited |
| `projects/litellm-gateway/tools/gateway_rules.py` | Retired slugs and key-reference rules both tools share |

```sh
python3 tools/build_rotation.py            # regenerate from the plan
python3 tools/build_rotation.py --check    # fail when the file has drifted (CI runs this)
python3 tools/lint_gateway.py              # plan + generated config, 0 errors expected
python3 tools/pin_digests.py --check       # offline: 4 images still tag-only until owner pins them
python3 tools/pin_digests.py               # owner machine: resolve digests + cosign verify + rewrite
```

Deploy steps, the RPM/TPM arithmetic (60 RPM / 250 000 TPM on the first Gemini
key), how to add a key or a provider, how to retire a credential without touching
Git, and the honest limits (time-based cooldown, retry latency, no observed
rotation) are in [docs/ROTATION.md](docs/ROTATION.md).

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
python3 tools/build_rotation.py --check
python3 tools/lint_gateway.py
```

134 tests: `tools/pin_digests.py` (check, rewrite, idempotency, immutable-digest cosign verification, cosign refusal, lint 4→0); the reader's behaviour on fixtures; the shipped bundle passing every
rule; for each rule — including the rotation and quota rules — a negative test that
breaks it and asserts the expected finding; the rotation builder's refusals
(literal key material, retired slug, a step with no keys, a lane with no tpm, a key
over its ceiling, too few retries for the pool, provider/model disagreement, a
shared terminal whose lanes disagree) and its command-line contract; the key-pool
expansion (one deployment per key, all under one model name, each with rpm and
tpm); and the reproducibility proof that the committed rotation config is exactly
its plan's render. A linter that cannot fail is not a linter, and a generated file
that is not reproducible is a file the next edit will contradict.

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
- **No rotation was observed.** Pool retry, fallback, cooldown, the 429
  pre-check and `drop_params` are LiteLLM's documented behaviour at the pinned
  image, read from the source document and the project's config shape — not
  measurements. Step 7 of [docs/ROTATION.md](docs/ROTATION.md) is the missing
  evidence: until one request is seen moving to a sibling key and then to the next
  provider, "rotation works" is a reading, not a fact.
- **The rpm/tpm ceilings are declared, not read from the provider.** They encode
  the owner's reading of the tier; the AI Studio dashboard stays authoritative,
  and a provider that counts tokens differently can still answer 429 slightly
  before the declared budget is spent.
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
