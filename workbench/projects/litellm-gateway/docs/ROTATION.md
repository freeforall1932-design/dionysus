# Rotation — key pools, provider hops, budgets, and the deploy runbook

**Status (2026-12-29):** the plan, the builder, the generated config, the lint
rules and the rotation tests are built and pass offline. **Nothing has been
deployed and no provider was called.** Every "what the proxy does" claim below is
a claim about LiteLLM's documented router behaviour at the pinned image, not an
observation.

## The shape of it

One plan file drives everything: `deploy/rotation_plan.json`. A **lane** is one
public model name (`cs-primary`, `npc-sim`). A lane has **steps** in the order
traffic should try them; a step names a provider, a model, and a **pool of
environment-variable names**. Each lane also carries the rate and token budget
per key.

```json
{"model_name": "cs-primary", "rpm": 45, "tpm": 200000,
 "steps": [
   {"provider": "gemini", "model": "gemini/gemini-3.5-flash-lite",
    "keys": ["GEMINI_API_KEY", "GEMINI_API_KEY_2"]},
   {"provider": "openai", "model": "openai/gpt-4.1-mini",
    "keys": ["OPENAI_API_KEY"], "shared": true}
 ]}
```

The `limits` block is the ceiling each credential may be asked for:

```json
"limits": {"gemini": {"rpm": 60, "tpm": 250000},
           "openai": {"rpm": 500, "tpm": 2000000}}
```

## What happens when a key hits its limit

The request keeps going, in this order:

1. **Another key of the same model.** Every key in a step is rendered as its own
   deployment **under the same model name**, so LiteLLM treats them as one group.
   A 429 on one key is retried on a sibling (`num_retries`), and the key that
   failed is benched for `cooldown_time` after `allowed_fails` failures — the
   next request in that window goes straight to a sibling.
2. **The next provider.** When the whole pool is exhausted or cooling down, the
   lane's `fallbacks` entry moves the request to the next step (the shared OpenAI
   terminal).
3. **An error.** Only when every key and every provider in the lane is out does
   the caller see a failure — which is the honest place for one.

This is the same shape as the Odysseus/Hermes key pool (`src/key_pool.py`,
`docs/KEY_POOL.md` in that repo): several credentials for one model, a cooldown
per credential, pick a healthy one. Here it is expressed as LiteLLM deployments
and router settings instead of a Python router, so the proxy does the work and the
plan stays declarative.

`num_retries` must be at least the largest pool: with two keys and one retry, a
rate-limited request could give up without ever trying the sibling. The builder
refuses that plan and the linter warns on a config that has it.

## The limits, and what they prevent

| Layer | Declared where | Produces |
|---|---|---|
| Per key, per minute | `rpm` (lane, override per step) | proxy-side enforcement: `enforce_model_rate_limits` answers **429 before** the provider call |
| Per key, per minute, tokens | `tpm` (same) | the same 429, for the budget that actually runs out on chat traffic |
| Per key, ceiling | `limits.<provider>` | **build failure** if a plan's declared load on one key exceeds it — caught here, not in production |
| Per consumer | `virtual_keys.json` (`rpm_limit`, `tpm_limit`, `max_budget`) | 429 / budget exceeded at the virtual key |

The numbers are **declared**, not discovered: they are the owner's reading of the
provider tier, and the provider's dashboard stays authoritative. What the build
guarantees is that the config agrees with the declaration — the arithmetic cannot
drift from the plan.

## What else produces an API error, and what stops it

| Failure | Provider answer | What this bundle does |
|---|---|---|
| Rate / token limit | 429 | `rpm`/`tpm` + `enforce_model_rate_limits` answer first; the pool and the fallback chain keep the request alive |
| Unsupported parameter for one provider | 400 | `litellm_settings.drop_params: true` drops it instead of failing |
| Stalled connection | timeout / 504 | `request_timeout` bounds the call; the deployment then counts as a failure and cools down |
| Retry storm on a dead key | repeated 5xx/429 | `allowed_fails` + `cooldown_time` bench it |
| Over-quota plan | — | build-time refusal from `limits` |
| **Context window exceeded** | 400 | **not guarded** — there is no `context_window_fallbacks` entry, and a guessed token count would be worse than none |
| **Content policy / safety block** | 400 | **not guarded** |
| **Credential missing at boot** | 401 | **not guarded** — the deploy runbook's step 2 checks the names exist |

The last three rows are the honest gaps: they are refused by the provider, not
prevented here.

## The files

| File | Role |
|---|---|
| `deploy/rotation_plan.json` | The source of truth: policy, limits, lanes, key pools. Hand-edited. Names environment variables, never keys. |
| `projects/litellm-gateway/tools/build_rotation.py` | Validates the plan, renders the config. `--check` fails on drift. |
| `deploy/litellm_config.rotation.yaml` | **Generated.** Committed so a reviewer can read exactly what would be deployed. Never hand-edit. |
| `projects/litellm-gateway/tools/lint_gateway.py` | Lints the bundle *and* the rotation config: plan validity, drift, credential references, ceilings, budgets, retry reach, fallback coverage, timeout. |

Why commit a generated file at all? Because the deployable artefact must be
reviewable in the same diff as the plan, and because drift is the failure mode
that matters: a config edited in place on the VM is a config nobody can
reproduce. CI runs `--check`, so the file and the plan cannot disagree in `main`.

## The policy block

```json
"policy": {
  "routing_strategy": "simple-shuffle",
  "num_retries": 3,
  "retry_after": 2,
  "allowed_fails": 2,
  "cooldown_time": 30,
  "request_timeout": 30,
  "drop_params": true,
  "terminal_alias": "fallback-model"
}
```

- `num_retries` is what spreads a request across the keys of a group before the
  lane falls back, so it must be ≥ the largest pool.
- `allowed_fails` + `cooldown_time` bench a deployment that keeps failing: after
  `allowed_fails` failures it is out of the router for `cooldown_time` seconds.
- `retry_after` keeps the retry interval at the value the source document already
  pinned.
- `request_timeout` bounds a stalled call; `drop_params` keeps an unsupported
  parameter from becoming a 400.
- `routing_strategy` stays `simple-shuffle` — the value the owner's source
  document pins. `usage-based-routing-v2` (Redis-backed, spreads by observed
  usage) is the option to evaluate **on the VM**, not a guess to ship untested.
- `terminal_alias` names the shared terminal group. Every lane's last step points
  at it, so the OpenAI key is subscribed once at the largest lane share rather
  than once per lane. Shared steps may list different keys; their pools are
  unioned into the one group.

Each generated entry carries `model_info.rotation_lane`, `rotation_step`,
`rotation_provider` and `rotation_key`. Those are provenance for whoever reads
`/model/info` during an incident — routing is driven by the group and the
`fallbacks` chain, not by that metadata (the shared terminal is
`rotation_step: 0`, meaning "not a lane step").

## The RPM and TPM arithmetic

Both are declared per deployment, so they are per-key figures:

| Deployment | Key | RPM | TPM |
|---|---|---|---|
| `cs-primary` | `GEMINI_API_KEY` | 45 | 200 000 |
| `cs-primary` | `GEMINI_API_KEY_2` | 45 | 200 000 |
| `npc-sim` | `GEMINI_API_KEY` | 15 | 50 000 |
| `fallback-model` | `OPENAI_API_KEY` | 45 | 200 000 |

The first Gemini key is asked for 45 + 15 = 60 RPM and 200 000 + 50 000 =
250 000 TPM — exactly the declared `gemini` ceiling, so the budget is used
without crossing it. The second key carries 45 / 200 000. The **consumer** side is
unchanged and still capped by `deploy/virtual_keys.json`: 45 + 15 = 60 RPM and
80 000 + 20 000 = 100 000 TPM in total, plus the per-key budgets.

## Runbook — deploy the rotation config

Everything below happens **on the Oracle A1 VM**, after the base bundle in
`deploy/` is already running. It has not been run here.

0. **Pin image digests on a machine with registry access** — automated by
   `python3 tools/pin_digests.py` (`--check` offline, `--dry-run`, or default to
   resolve via `docker buildx imagetools inspect`, `cosign verify` ghcr.io, rewrite
   atomically and re-run `lint_gateway.py`). Manual equivalent:
   (owner constraint:
   never a floating tag). The sandbox cannot reach `ghcr.io` / Docker Hub, so
   `deploy/docker-compose.yml` still carries 4 `image-not-digest-pinned`
   lint warnings; resolve each tag to its `sha256` digest before deploying and
   replace `image: <repo>:<tag>` with `image: <repo>:<tag>@sha256:<digest>`:
   ```sh
   for image in ghcr.io/berriai/litellm-database:v1.108.35 postgres:16-alpine redis:7-alpine; do
     docker manifest inspect "$image" >/dev/null   # confirms the manifest is reachable
     docker buildx imagetools inspect "$image" | grep 'Digest:'
   done
   cosign verify ghcr.io/berriai/litellm-database:v1.108.35   # verify signature before pulling
   python3 tools/lint_gateway.py   # expect 0 errors, 0 warnings
   ```
   Re-check the `v1.108.35` advisory status on the deploy date (see
   `docs/LITELLM_PIN_RESEARCH.md` in the migrated Odyssey handoff).

1. **Regenerate and verify locally, commit, push.**

   ```sh
   cd workbench/projects/litellm-gateway
   python3 tools/build_rotation.py            # rewrites deploy/litellm_config.rotation.yaml
   python3 tools/build_rotation.py --check    # must print "matches its plan"
   python3 tools/lint_gateway.py              # 0 errors
   python3 -m unittest discover -s tests -q
   ```

2. **Confirm every credential the plan names exists in the VM's `.env`:**

   ```sh
   ssh ubuntu@<vm> 'cd ~/litellm-gateway && grep -c "^GEMINI_API_KEY=" .env'
   ssh ubuntu@<vm> 'cd ~/litellm-gateway && grep -c "^GEMINI_API_KEY_2=" .env'
   ssh ubuntu@<vm> 'cd ~/litellm-gateway && grep -c "^OPENAI_API_KEY=" .env'
   ```

   Each must print `1`. A name in the plan with no matching line starts the proxy
   with that deployment unusable — the pool silently shrinks.

3. **Copy the two files** (plan for the record, generated config for the mount):

   ```sh
   scp deploy/rotation_plan.json deploy/litellm_config.rotation.yaml \
       ubuntu@<vm>:~/litellm-gateway/
   ```

4. **Point the compose mount at the rotation config.** In `docker-compose.yml` on
   the VM, change the litellm volume from
   `./litellm_config.yaml:/app/config.yaml:ro` to
   `./litellm_config.rotation.yaml:/app/config.yaml:ro`. Do not overwrite
   `litellm_config.yaml`: keeping both means the rollback in step 8 is a
   one-line edit.

5. **Recreate only the proxy:**

   ```sh
   ssh ubuntu@<vm> 'cd ~/litellm-gateway && docker compose up -d --no-deps litellm'
   ```

6. **Verify it came up and knows its groups and budgets:**

   ```sh
   ssh ubuntu@<vm> 'cd ~/litellm-gateway && docker compose logs --tail=50 litellm'
   curl -fsS http://127.0.0.1:4000/health/readiness     # through your SSH tunnel
   curl -fsS -H "Authorization: Bearer $LITELLM_MASTER_KEY" \
        http://127.0.0.1:4000/model/info | python3 -m json.tool | head -60
   ```

   `/model/info` must list `cs-primary` **twice** (one per Gemini key),
   `npc-sim` once and `fallback-model` once, each with its `rpm`, `tpm` and the
   `rotation_key` name. If a group is missing, the mount is pointing at the old
   config — step 4 did not take.

7. **Prove rotation, in a maintenance window with the customer-service client
   stopped.** Both checks use a deliberately broken credential, restored
   immediately after.

   ```sh
   # (a) key rotation: lower GEMINI_API_KEY's quota in AI Studio (or typo it).
   #     cs-primary should keep serving on GEMINI_API_KEY_2, and the benched
   #     deployment should be named by its rotation_key in the logs.
   # (b) provider rotation: break both Gemini keys. The lane should continue on
   #     fallback-model (OpenAI).
   docker compose logs -f litellm | grep -i "cooldown\|retry\|fallback"
   ```

   Case (a) is the Hermes-shaped behaviour: the same model name keeps answering
   because a sibling key took over. Case (b) is the provider hop. **This step is
   the one that turns the runbook into evidence** — until it is done, "rotation
   works" is a reading of the config, not a fact.

8. **Roll back** by restoring the original mount line and recreating the proxy:

   ```sh
   ssh ubuntu@<vm> 'cd ~/litellm-gateway && sed -i "s#litellm_config.rotation.yaml#litellm_config.yaml#" docker-compose.yml && docker compose up -d --no-deps litellm'
   ```

## Adding a key

1. Add the name to `deploy/.env.example` as a placeholder and the real value to
   the VM's `.env`.
2. Add the name to the `keys` list of the step it should serve.
3. Keep the declared budget honest: the new key's share is the step's `rpm`/`tpm`,
   and the builder checks it against `limits`.
4. Regenerate, lint, run the tests, deploy steps 3–7.

The deployment count goes up by one, it joins the existing model name, and
`num_retries` starts spreading requests across it.

## Adding a provider

1. Add a step to the lanes that should use it, before the shared terminal, with
   `provider`, `model`, `keys` and (if it differs from the lane) `rpm`/`tpm`.
2. Add its ceiling to `limits`; a provider without a ceiling is refused.
3. Add the credential name to `.env.example` (placeholder) and to the VM `.env`.
4. Regenerate, lint, run the tests. The builder refuses a model string that
   belongs to a different provider, a retired slug, an empty key list, a key over
   its ceiling, and a shared terminal whose lanes disagree about provider or
   model.
5. Deploy steps 3–7 above.

## Retiring or replacing a key

Rotate the credential at the provider, update `.env` on the VM, then
`docker compose up -d --no-deps litellm`. The plan does not change when the
*secret* changes — it names the environment variable. If the key is retired
entirely, remove its name from the step's `keys` list and regenerate.

## Known limits

- **No live proxy behaviour was observed.** Pool retry, fallback, cooldown, 429
  pre-checks and `drop_params` are documented LiteLLM behaviour at `v1.108.35`,
  not measurements. Step 7 is where that gap closes.
- **Cooldown is time-based, not probed.** After `cooldown_time` a benched
  deployment is eligible again; if its key is still rate-limited, it costs a
  failed request per cooldown window. Nothing here probes a key's health.
- **`simple-shuffle` ignores how loaded a key is.** With several keys in a pool
  the router picks among the eligible ones; it does not steer to the least
  recently used. `usage-based-routing-v2` is the option to evaluate on the VM.
- **Retries cost latency.** `num_retries: 3` across a two-key pool means a request
  can spend up to three retry intervals before the lane falls back. If latency
  matters more than completeness for one consumer, lower `num_retries` — but keep
  it at least the pool size or rotation stops being reliable.
- **Declared budgets are not verified quotas.** `limits` encodes the owner's
  reading of the provider tier; the dashboard is authoritative, and a provider
  that counts tokens differently from LiteLLM can still answer 429 slightly
  before the declared budget is spent.
- **Cost is fallback-shaped.** The OpenAI terminal is a different provider with
  its own price; a sustained Gemini outage moves live traffic onto it. The
  virtual-key budgets still cap the spend, but the invoice moves with the
  rotation.
