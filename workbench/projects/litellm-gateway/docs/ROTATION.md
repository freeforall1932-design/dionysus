# Rotation — key pools, provider hops, and the deploy runbook

**Status (2026-12-29):** the plan, the builder, the generated config, the lint
rules and the rotation tests are built and pass offline. **Nothing has been
deployed and no provider was called.** Every "what the proxy does" claim below is
a claim about LiteLLM's documented router behaviour at the pinned image, not an
observation.

## The shape of it

One plan file drives everything: `deploy/rotation_plan.json`. A **lane** is one
public model name (`cs-primary`, `npc-sim`). A lane has **steps** in the order
traffic should try them; a step names a provider, a model, and a **pool of
environment-variable names**.

```json
{"model_name": "cs-primary", "rpm": 45,
 "steps": [
   {"provider": "gemini", "model": "gemini/gemini-3.5-flash-lite",
    "keys": ["GEMINI_API_KEY", "GEMINI_API_KEY_2"]},
   {"provider": "openai", "model": "openai/gpt-4.1-mini",
    "keys": ["OPENAI_API_KEY"], "shared": true}
 ]}
```

That one shape produces two rotations:

| Rotation | Expressed by | Generated as | What it buys |
|---|---|---|---|
| **Key** | several `keys` in one step | one deployment per key, all under the step's `model_name` | a 429 or a dead key is retried on a sibling key in the same pool before the lane moves on |
| **Provider** | several steps in one lane | a fallback chain between the steps' model names | when a whole pool is exhausted or cooling down, the lane continues on a different provider |

Both rely on the same router machinery: `num_retries` spreads a request across
the deployments of a group, `allowed_fails` + `cooldown_time` bench a deployment
that keeps failing, and the `fallbacks` entry moves the lane to its next step.

## The files

| File | Role |
|---|---|
| `deploy/rotation_plan.json` | The source of truth: policy, lanes, key pools. Hand-edited. Names environment variables, never keys. |
| `projects/litellm-gateway/tools/build_rotation.py` | Validates the plan, renders the config. `--check` fails on drift. |
| `deploy/litellm_config.rotation.yaml` | **Generated.** Committed so a reviewer can read exactly what would be deployed. Never hand-edit. |
| `projects/litellm-gateway/tools/lint_gateway.py` | Lints the bundle *and* the rotation config: plan validity, drift, credential references, fallback coverage, cooldown policy. |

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
  "terminal_alias": "fallback-model"
}
```

- `num_retries` is what spreads a request across the keys of a group before the
  lane falls back. With a one-key step it only covers transient errors.
- `allowed_fails` + `cooldown_time` bench a deployment that keeps failing: after
  `allowed_fails` failures it is out of the router for `cooldown_time` seconds,
  so requests go to its siblings or to the next step instead of hammering it.
- `retry_after` keeps the retry interval at the value the source document already
  pinned.
- `routing_strategy` stays `simple-shuffle` — the value the owner's source
  document pins. `usage-based-routing-v2` (Redis-backed, spreads by observed
  usage) is the option to evaluate **on the VM**, not a guess to ship untested.
- `terminal_alias` names the shared terminal group. Every lane's last step points
  at it, so the OpenAI key is subscribed once at the largest lane share (45 RPM)
  rather than once per lane. Shared steps may list different keys; their pools are
  unioned into the one group.

Each generated entry carries `model_info.rotation_lane`, `rotation_step`,
`rotation_provider` and `rotation_key`. Those are provenance for whoever reads
`/model/info` during an incident — routing is driven by the group and the
`fallbacks` chain, not by that metadata (the shared terminal is
`rotation_step: 0`, meaning "not a lane step").

## The RPM arithmetic

`rpm` is declared per deployment, so it is a per-key figure:

| Deployment | Key | RPM |
|---|---|---|
| `cs-primary` | `GEMINI_API_KEY` | 45 |
| `cs-primary` | `GEMINI_API_KEY_2` | 45 |
| `npc-sim` | `GEMINI_API_KEY` | 15 |
| `fallback-model` | `OPENAI_API_KEY` | 45 |

So the first Gemini key is asked for 45 + 15 = 60 RPM and the second for 45 —
each key's load is visible in the file instead of being an implicit share. The
**consumer** side is unchanged and still capped by
`deploy/virtual_keys.json`: 45 + 15 = 60 RPM in total, the shared tier from the
source document, which the linter enforces.

## Runbook — deploy the rotation config

Everything below happens **on the Oracle A1 VM**, after the base bundle in
`deploy/` is already running. It has not been run here.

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

6. **Verify it came up and knows its groups:**

   ```sh
   ssh ubuntu@<vm> 'cd ~/litellm-gateway && docker compose logs --tail=50 litellm'
   curl -fsS http://127.0.0.1:4000/health/readiness     # through your SSH tunnel
   curl -fsS -H "Authorization: Bearer $LITELLM_MASTER_KEY" \
        http://127.0.0.1:4000/model/info | python3 -m json.tool | head -40
   ```

   `/model/info` must list `cs-primary` **twice** (one per Gemini key),
   `npc-sim` once and `fallback-model` once, with the RPMs from the generated
   file. If the proxy starts but a group is missing, the mount is pointing at the
   old config — step 4 did not take.

7. **Prove rotation, without faking a quota event.** Do this in a maintenance
   window with the customer-service client stopped. Both checks use a deliberately
   broken credential, restored immediately after.

   ```sh
   # (a) key rotation: break only the second Gemini key. cs-primary should keep
   #     serving on the first one; the broken deployment should stay benched.
   # (b) provider rotation: break both Gemini keys. The lane should continue on
   #     fallback-model (OpenAI).
   docker compose logs -f litellm | grep -i "fallback\|cooldown\|retry"
   ```

   A correct setup shows the failing deployment named by its `rotation_key` in the
   logs, a retry that succeeds on a sibling (case a), and a hop to the OpenAI
   group (case b). **This step is the one that turns the runbook into evidence** —
   until it is done, "rotation works" is a reading of the config, not a fact.

8. **Roll back** by restoring the original mount line and recreating the proxy:

   ```sh
   ssh ubuntu@<vm> 'cd ~/litellm-gateway && sed -i "s#litellm_config.rotation.yaml#litellm_config.yaml#" docker-compose.yml && docker compose up -d --no-deps litellm'
   ```

## Adding a key

1. Add the name to `deploy/.env.example` as a placeholder and the real value to
   the VM's `.env`.
2. Add the name to the `keys` list of the step it should serve.
3. Regenerate, lint, run the tests, deploy steps 3–7.

Nothing else changes: the deployment count goes up by one, it joins the existing
model name, and `num_retries` starts spreading requests across it.

## Adding a provider

1. Add a step to the lanes that should use it, before the shared terminal, with
   `provider`, `model` and `keys`.
2. Add the credential name to `.env.example` (placeholder) and to the VM `.env`.
3. Regenerate, lint, run the tests. The builder refuses a model string that
   belongs to a different provider, a retired slug, an empty key list, and a
   shared terminal whose lanes disagree about provider or model.
4. Deploy steps 3–7 above.

## Retiring or replacing a key

Rotate the credential at the provider, update `.env` on the VM, then
`docker compose up -d --no-deps litellm`. The plan does not change when the
*secret* changes — it names the environment variable. If the key is retired
entirely, remove its name from the step's `keys` list and regenerate.

## Known limits

- **No live proxy behaviour was observed.** Pool retry, fallback, cooldown and
  retry semantics are documented LiteLLM router behaviour at `v1.108.35`, not
  measurements. Step 7 is where that gap closes.
- **Cooldown is time-based, not probed.** After `cooldown_time` a benched
  deployment is eligible again; if its key is still rate-limited, it costs a
  failed request per cooldown window. Nothing here probes a key's health.
- **`simple-shuffle` ignores how loaded a key is.** With several keys in a pool
  the router picks among the eligible ones; it does not steer to the least
  recently used. `usage-based-routing-v2` is the option to evaluate on the VM.
- **Retries cost latency.** `num_retries: 3` across a two-key pool means a
  request can spend up to three retry intervals before the lane falls back. If
  latency matters more than completeness, lower `num_retries` and accept faster
  fallback.
- **Cost is fallback-shaped.** The OpenAI terminal is a different provider with
  its own price; a sustained Gemini outage moves live traffic onto it. The
  virtual-key budgets in `deploy/virtual_keys.json` still cap the spend, but the
  invoice moves with the rotation.
- **Per-key RPM is declared, not discovered.** The numbers come from the plan;
  the provider's actual limits are per project/model/tier and can differ.
