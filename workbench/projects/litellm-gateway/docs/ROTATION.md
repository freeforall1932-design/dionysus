# Provider rotation — plan, generated config, and the deploy runbook

**Status (2026-12-29):** the plan, the generator, the generated config, the lint
rules and 50 offline tests (34 for the builder, 16 for the rotation lint rules)
are built and pass. **Nothing has been deployed and no provider was called.**
Every "what the proxy does" claim below is a claim about LiteLLM's documented
router behaviour at the pinned image, not an observation.

## What rotates, and what does not

The owner's guardrails (research 2026-12-24, binding — see
`workbench/research/free-provider-integrations-2026-12-24.md` §"Executive
findings", and the header of
`workbench/projects/kazusa/overlay/src/provider/google.ts`) forbid pooling keys or
clustering accounts to multiply one project's quota. Google's limits are per
project, model and tier; a second key from the same project buys nothing, and a
second account is quota evasion.

So this bundle rotates **providers**, not keys:

| Rotates | Does not rotate |
|---|---|
| Which *provider* serves a lane when the current one is cooling down | Two keys of the same provider |
| Cooldown/failure bookkeeping in split Redis | A second Google account, or a Google-hosted OpenRouter mirror |
| The fallback hop, which must always change provider | Anything that replays a partially generated tool call elsewhere |

A **lane** is one public model name (`cs-primary`, `npc-sim`). Each lane lists
providers in the order traffic should try them. Today there are two owned
providers, so every lane is a two-hop lane: Gemini first, OpenAI second. Add a
third owned provider to the plan and every lane grows a third hop with no code
change.

## The files

| File | Role |
|---|---|
| `deploy/rotation_plan.json` | The source of truth: policy + lanes. Hand-edited. Carries environment-variable *names*, never keys. |
| `projects/litellm-gateway/tools/build_rotation.py` | Validates the plan and renders the config. `--check` fails on drift. |
| `deploy/litellm_config.rotation.yaml` | **Generated.** Committed so a reviewer can read exactly what would be deployed. Never hand-edit. |
| `projects/litellm-gateway/tools/lint_gateway.py` | Lints the bundle *and* the rotation config: plan validity, drift, credential references, tier arithmetic, fallback coverage. |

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
  "allow_same_provider_pool": false,
  "terminal_alias": "fallback-model"
}
```

- `allowed_fails` + `cooldown_time` are what turn a rate-limited provider into a
  *benched* one: after `allowed_fails` failures the deployment is out of the
  router for `cooldown_time` seconds, so the next request goes to the next hop
  instead of hammering a 429.
- `num_retries` covers transient failures *within* a hop; the fallback chain
  covers the hop itself.
- `retry_after` keeps the retry interval at the value the source document
  already pinned.
- `routing_strategy` stays `simple-shuffle` — the value the owner's source
  document pins. With one deployment per provider a lane has nothing to
  load-balance, so rotation does not need `usage-based-routing-v2`; that switch
  is an optimisation to evaluate **on the VM**, not a guess to ship untested.
- `allow_same_provider_pool` exists only so the decision is visible. Setting it
  true requires the owner's written approval; the linter then downgrades the
  same-provider finding from an error to a warning instead of hiding it.
- `terminal_alias` names the one shared terminal deployment. The last step of
  every lane points at it, so the OpenAI account is subscribed once, at the
  largest lane share (45 RPM), not once per lane.

Each generated entry also carries `model_info.rotation_lane`, `rotation_step` and
`rotation_provider`. Those are provenance for whoever reads `/model/info` during
an incident; routing is driven by the `fallbacks` chain, not by that metadata
(the shared terminal is `rotation_step: 0`, meaning "not a lane step").

## The tier arithmetic

The two Gemini-backed lanes are 45 + 15 = 60 RPM, exactly the shared tier of one
Gemini project. The generator refuses a plan above it, and the linter re-checks
the *rendered* config, so raising `cs-primary` to 60 fails twice rather than
deploying an over-subscribed project.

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

2. **Confirm the keys exist in the VM's `.env`.** One key per provider, no
   spare Gemini key:

   ```sh
   ssh ubuntu@<vm> 'grep -c "GEMINI_API_KEY" ~/litellm-gateway/.env'
   ssh ubuntu@<vm> 'grep -c "OPENAI_API_KEY" ~/litellm-gateway/.env'
   ```

   Both must print `1`. A second Gemini key is out of policy (see above), not a
   spare.

3. **Copy the two files** (plan for the record, generated config for the mount):

   ```sh
   scp deploy/rotation_plan.json deploy/litellm_config.rotation.yaml \
       ubuntu@<vm>:~/litellm-gateway/
   ```

4. **Point the compose mount at the rotation config.** In
   `docker-compose.yml` on the VM, change the litellm volume from
   `./litellm_config.yaml:/app/config.yaml:ro` to
   `./litellm_config.rotation.yaml:/app/config.yaml:ro`. Do not overwrite
   `litellm_config.yaml`: keeping both means the rollback in step 8 is a
   one-line edit.

5. **Recreate only the proxy:**

   ```sh
   ssh ubuntu@<vm> 'cd ~/litellm-gateway && docker compose up -d --no-deps litellm'
   ```

6. **Verify it came up and knows its lanes:**

   ```sh
   ssh ubuntu@<vm> 'cd ~/litellm-gateway && docker compose logs --tail=50 litellm'
   curl -fsS http://127.0.0.1:4000/health/readiness     # through your SSH tunnel
   curl -fsS -H "Authorization: Bearer $LITELLM_MASTER_KEY" \
        http://127.0.0.1:4000/model/info | python3 -m json.tool | head -40
   ```

   `/model/info` must list `cs-primary`, `npc-sim` and `fallback-model` with the
   RPMs from the generated file. If the proxy starts but a lane is missing, the
   mount is pointing at the old config — step 4 did not take.

7. **Prove rotation, without faking a quota event.** A safe check is to make one
   provider unusable for a single request and watch the hop, in a maintenance
   window, with the customer-service client stopped:

   ```sh
   # Temporarily typo the Gemini key on the VM, send one request, watch the logs,
   # then put the key back and restart.
   docker compose logs -f litellm | grep -i "fallback\\|cooldown"
   ```

   A correct setup shows a failed `gemini/...` call followed by a successful
   `openai/...` call for the same model name, and the Gemini deployment entering
   cooldown. **This step is the one that turns the runbook into evidence** — until
   it is done, "rotation works" is a reading of the config, not a fact.

8. **Roll back** by restoring the original mount line and recreating the proxy:

   ```sh
   ssh ubuntu@<vm> 'cd ~/litellm-gateway && sed -i "s#litellm_config.rotation.yaml#litellm_config.yaml#" docker-compose.yml && docker compose up -d --no-deps litellm'
   ```

## Adding a provider later

1. Add a step to each lane in `deploy/rotation_plan.json` (before the shared
   terminal step) with `provider`, `model`, `key_env`.
2. Add the credential name to `.env.example` as a placeholder and to the VM
   `.env` with the real key.
3. Regenerate, lint, run the tests. The builder fails the plan if the model
   string and the provider disagree, if a retired slug appears, or if the Gemini
   arithmetic goes over the tier.
4. Deploy with steps 3–7 above.

Do **not** add a second step with the same `provider` and a different `key_env`:
that is the blocked design, and both the builder and the linter refuse it.

## Retiring or replacing a key

Rotate credentials at the provider, update `.env` on the VM, then
`docker compose up -d --no-deps litellm`. The plan does not change: it names the
environment variable, not the secret. That is the point of the reference form —
a key rotation never touches Git.

## Known limits

- **No live proxy behaviour was observed.** Fallback, cooldown and retry
  semantics are documented LiteLLM router behaviour at `v1.108.35`, not
  measurements. Step 7 is where that gap closes.
- **`simple-shuffle` with one deployment per provider** means a lane has no
  in-hop alternative; a request either succeeds on Gemini, or is retried there
  `num_retries` times, then falls back. That is rotation, not request-level load
  balancing across providers. `usage-based-routing-v2` is the option to evaluate
  on the VM if a lane ever has more than one deployment.
- **Health of a benched provider is time-based, not probed.** After
  `cooldown_time` the deployment is eligible again; if the provider is still
  rate-limited, the same hop fails again. This costs one failed request per
  cooldown window, and no probe exists here to avoid it.
- **Cost is fallback-shaped.** The OpenAI terminal is a different provider with
  its own price; a sustained Gemini outage moves live traffic onto it. The
  virtual-key budgets in `deploy/virtual_keys.json` still cap the spend, but the
  invoice moves with the rotation.
