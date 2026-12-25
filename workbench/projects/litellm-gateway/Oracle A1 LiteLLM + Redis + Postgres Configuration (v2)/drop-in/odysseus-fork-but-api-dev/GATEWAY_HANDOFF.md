# Gateway handoff — the standalone Oracle A1 LiteLLM gateway

**Read this before you start.** This is a work brief handed to the next agent
session in this repository. It says what was prepared, what has not been done,
and exactly what to do next. Nothing here has been built or run.

**Date:** 2026-12-25 · **Prepared by:** an Arena agent session in
`freeforall1932-design/dionysus` · **Status:** *documented, not built*

---

## 0. Where this came from, and why it is here

The owner captured an audited LiteLLM-proxy configuration for an Oracle Cloud
Always Free instance (`VM.Standard.A1.Flex`, 2 ARM OCPUs / 12 GB), serving two
workloads: a **customer-service backend** (production traffic, single server)
and a **400-entity NPC/world simulation** (300 characters + 100 NPCs, a side
project).

That configuration is now in this repository as **`docs/ORACLE_A1_LITELLM_GATEWAY.md`**,
with the pin question in `docs/LITELLM_PIN_RESEARCH.md` and the work items in
`WORKLIST.md` **Track F**.

It is in *this* repository because this repository already owns the LiteLLM
story: the key pool (`docs/KEY_POOL.md`), the pacer (`src/hermes_pacer.py`), the
in-process router (`src/hermes_router.py`), and the generated router config
(`config/hermes_models.yaml`). A second LiteLLM is a decision this repo's
maintainers should make, not one to make elsewhere.

**Do not merge the two LiteLLMs.** `config/hermes_models.yaml` is *generated*
from `.env` by `src/hermes_models.py`. The gateway's `litellm_config.yaml` is
hand-maintained and lives on a different host. Merging them is the easy mistake
and it is forbidden. See `WORKLIST.md` task **F5**.

---

## 1. What exists and what does not

| | |
|---|---|
| **Exists** | this handoff, the deployment design document, the pin analysis, the work items (F1–F5), two README nav links |
| **Does not exist** | the deployed stack, the running proxy, the virtual keys, the worker queue, any consumer wiring, any test |
| **Changed** | **five markdown files.** No runtime code, no configuration, no dependency, no test. The embedded router, key pool, pacer and council are untouched. |

Files that changed, and how:

| Path | State | Change |
|---|---|---|
| `docs/ORACLE_A1_LITELLM_GATEWAY.md` | **new** | the deployment design: isolation boundary, split Redis, pin reconciliation, queueing and ops, the captured `litellm_config.yaml`, consumers, pre-deploy checklist |
| `GATEWAY_HANDOFF.md` | **new** | **this file** — the pickup brief: what was prepared, what was not done, what to do next |
| `docs/LITELLM_PIN_RESEARCH.md` | **replaced** | one added paragraph pointing at the second LiteLLM and explaining why the limit-handling layering inverts there |
| `WORKLIST.md` | **replaced** | adds **Track F** (F1 pin, F2 deploy, F3 worker queue, F4 consumers, F5 the no-merge guard), pointing at this handoff as the entry point |
| `README.md` | **replaced** | two added nav links: the gateway design doc and this handoff |

`SESSION_HANDOFF.md` is deliberately **not** modified. It is a living document,
rewritten every session, so replacing it wholesale would risk discarding newer
work. Reach this brief through the README nav or the Track F line in
`WORKLIST.md` instead.

---

## 2. The two findings that shaped this

Both came from reading *this* repository, not from the configuration document.

### 2.1 The pinned image conflicts with this repo's own pin research

The captured compose pins `ghcr.io/berriai/litellm-database:v1.108.35`. In this
repository:

- the **enforced floor** is `1.100.4` (`tests/test_litellm_pin_advisories.py`),
- the **tested/target** version is `1.113.4` (the live router test runs
  against that),
- `v1.108.35` sits **between** them — above the floor, below what is tested,
  and never audited here.

So the captured tag is not automatically safe just because it is pinned. **This
is task F1 and it blocks everything else.** Resolve it one of two ways:

- bump the gateway to `v1.113.4`, the version already exercised by
  `tests/test_hermes_router_e2e.py`; **or**
- extend the advisory audit to cover `v1.108.35` and pin it in
  `tests/test_litellm_pin_advisories.py`.

The Oct 21, 2026 supply-chain incident is why `cosign` verification of the
exact digest is on the pre-deploy checklist. Never `:latest`, `:main-latest`,
`:main-stable`.

### 2.2 The two LiteLLMs must never be merged

| | Embedded router | Oracle gateway |
|---|---|---|
| Config | `config/hermes_models.yaml` — **generated** from `.env` | `litellm_config.yaml` — **hand-maintained** |
| Host | this app's own container | a separate Oracle VM |
| Keys | NVIDIA NIM / OpenRouter pools | one tiered Gemini project + one direct OpenAI key |
| Traffic | this app's chat, agents, council | the customer-service backend and the NPC simulation |

The gateway is a **second** deployment, not a replacement for the embedded
router. Task F5 is a standing guard.

---

## 3. Do this next

Work the tasks in `WORKLIST.md` **Track F** in order. Each is sized S or M and
has its own acceptance line.

**F1 — Resolve the image pin** *(do this first; it blocks F2)*
- Decide `v1.113.4` vs auditing `v1.108.35`.
- Re-check the advisory counts and the Oct 21, 2026 incident scope **on the
  deploy date**. These are vendor-side facts and they go stale.
- Verify the image signature on the exact digest with `cosign` before pulling.

**F2 — Deploy the gateway stack**
- Provision `VM.Standard.A1.Flex` and confirm the pinned tag has an `arm64`
  build — the host is ARM, and an image without an `arm64` manifest will not
  start.
- Bring up Postgres 16 + **split Redis** + the proxy:
  `redis-cache` uses `allkeys-lru` (regenerable prompt cache only);
  `redis-state` uses `noeviction` + `appendonly yes` (rate-limit counters and
  cooldowns must never be silently evicted). All ports bind `127.0.0.1`.
- Wait for `/health/readiness` — it validates DB connectivity; `/health/liveliness`
  does not.
- Create the two virtual keys, then exercise one call per key and confirm the
  caps reject the expected call.
- Daily off-VM `pg_dump`; back up `LITELLM_SALT_KEY` **off-host** — losing it
  makes the encrypted Postgres credentials unreadable.

**F3 — Put an async worker queue in front of the NPC simulation**
- The 400-entity simulation must not call the gateway directly. LiteLLM answers
  `429` at the rpm cap, and **a rate limiter is not a job queue**. Needs an
  async worker queue (RQ / Celery / `asyncio`+Redis) with exponential backoff
  and jitter, plus Batch API dispatch so the 300 characters + 100 NPCs are
  amortised instead of sent one request at a time.
- Confirm the two key RPM caps (45 + 15 = 60) stay inside the shared Gemini
  project tier under load.

**F4 — Wire the consumers**
- Customer-service backend → OpenAI-compatible `/v1` with the
  `customer-service-prod` key.
- Chatbox AI → accepts an OpenAI-compatible base URL
  (`src/shared/models/openai-compatible.ts`); pair with Track D and decide
  whether the gateway or the app's own provider pool serves Chatbox.
- Kazusa (`freeforall1932-design/kazusa-fork`) → its provider layer stores a
  custom provider's **address** + models + key on the key's auth profile
  (`apps/kazusa/plugins/kazusa/src/providers/custom.ts`), which is exactly the
  shape an OpenAI-compatible gateway address takes. That fork has **no owner
  commits yet** — this needs an owner decision on whether to open a PR there.
- Decepticon stays out of scope: per E7 the owner decided the gateway + MCP
  server are a separate add-on product (`docs/DECEPTICON_ADDON_PLAN.md`).

**F5 — Keep the gateway out of this repo's generated config** *(standing guard)*
- No merge of the two LiteLLMs, ever.

---

## 4. The owner's hard constraints — do not re-propose these

These came from the owner's own consolidated architecture report. They are
decisions, not suggestions.

- **Video compute is cloud-only.** Routing encodes through the local RTX 3050 Ti
  Mobile is excluded by owner requirement, not by capability.
- **Two accounts, kept separate.** One personal, one business. The risk being
  managed is an account ban and the loss of prepaid balance or data, not
  throughput. The commercial customer-service workload goes on the Oracle host;
  the personal side stays on a residential IP.
- **Official org constructs.** Gemini/OpenAI project-scoped keys; the Gemini key
  restricted to `generativelanguage.googleapis.com`.
- **Fall back to a different provider on `429`** — never to a duplicate account
  and never to a Google-hosted OpenRouter mirror. The captured
  `fallback-model` is `openai/gpt-4.1-mini` on a direct OpenAI key, deliberately
  not Google via OpenRouter.
- **Never a floating image tag.**
- **Active model slugs only.** `gemini/gemini-3.5-flash-lite` and
  `openai/gpt-4.1-mini`. `gemini-2.5-flash` is deprecated and must not be
  resurrected.
- **Off-VM backups** — daily `pg_dump`, and the salt key.

Rejected architectures, with reasons, are in
`docs/ORACLE_A1_LITELLM_GATEWAY.md` and in the source report. Do not re-propose
local-GPU encoding, Oracle/GitHub-Actions CPU paired with a cloud GPU,
GitHub Actions free runners for encoding, or a datacenter VPN/rotating-IP proxy
for multi-key evasion.

---

## 5. Verify before you claim anything

- `python3 -m unittest -v tests.test_litellm_pin_advisories` — the pin floor
  and requirements/doc pins must stay green.
- `tests/test_hermes_router_e2e.py` — the live router path against a stub at
  litellm `1.113.4`.
- The repo's doc guard (`tests/test_frontend_architecture_doc_links.py`) only
  scans `docs/frontend-architecture/`, so the new document is outside its scope.
  The orphan-asset guard (`tests/test_docs_no_orphan_images.py`) covers
  `website/` and `assets/branding/`, and the new document contains no images.
- **Public PRs target `dev`, not `main`** (`CONTRIBUTING.md`). Runtime changes
  require execution evidence, not just a green CI badge. If you build part of
  this, bring that evidence.

---

## 6. Not verified — do not claim otherwise

- **No app/runtime validation was performed.** The change is documentation and a
  worklist, and that gap is stated on purpose.
- **Nothing is deployed.** No Oracle instance, no Docker daemon, no provider key
  and no LiteLLM process ran. The stack has never been started, so **no claim is
  made that it boots** or that the virtual-key endpoints behave as documented.
- **The model slugs, the advisory counts for `v1.108.35` and the Oct 21, 2026
  incident scope are dated vendor facts.** Re-check them on the deploy date.
- **The Oracle Always Free specs were not re-verified** — 2 OCPU / 12 GB /
  200 GB is the figure as captured.

---

## 7. Where the source material came from

The configuration was supplied by the owner as a Google Drive markdown, then
audited against this repository's source. The audit, the 62-repository survey
that placed this work here, and the reusable deploy bundle with its constraint
linter live in the sibling repository:

- `freeforall1932-design/dionysus` → `workbench/projects/litellm-gateway/`
  — the deploy bundle (`docker-compose.yml`, `litellm_config.yaml`,
  `.env.example`, `virtual_keys.json`), a linter that checks the bundle against
  every constraint in §4 above, and the survey
  `workbench/research/repo-benefit-audit-2026-12-25.md`.

The linter is offline and read-only. It checks the *shape and the rules* of the
bundle; it never proves the stack runs.
