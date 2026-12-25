# Staged PR — odysseus-fork-but-api-dev

A complete, ready-to-apply change for
`freeforall1932-design/odysseus-fork-but-api-dev`, prepared on 2026-12-25 and
**not yet pushed** (see *Why it is not pushed* below).

| File | What it is |
|---|---|
| `oracle-a1-litellm-gateway.patch` | The full diff against the repo's `main` tip (`683ddbc`): one new doc, plus the `WORKLIST.md`, `README.md` and `docs/LITELLM_PIN_RESEARCH.md` edits |

## What the change does

Captures the owner's standalone LiteLLM gateway (Oracle Cloud Always Free, 2 ARM
OCPU / 12 GB) as a deployment design, and records the open decisions as
**Track F** in `WORKLIST.md`.

Four files change:

| File | Change |
|---|---|
| `docs/ORACLE_A1_LITELLM_GATEWAY.md` | **new** — the deployment design |
| `WORKLIST.md` | **new Track F** — pin (F1), deploy (F2), worker queue (F3), consumer wiring (F4), no-merge guard (F5) |
| `docs/LITELLM_PIN_RESEARCH.md` | a pointer to the second LiteLLM, and why the limit-handling layering inverts there |
| `README.md` | nav link |

## Why this repo

It is the AI-team / API-dev repo and the home of the LiteLLM work already in
place: `docs/LITELLM_PIN_RESEARCH.md` (the pin audit),
`docs/KEY_POOL.md`, and the generated `config/hermes_models.yaml` router config.
The gateway's virtual-key, budget and rate-limit model is the piece that repo's
active key-pool work (Track B: rotate pooled keys; B12: fingerprint cache) does
not yet have a deployment for.

## The two findings worth reading before merging

1. **The pin conflicts.** The captured image tag `v1.108.35` sits **above** the
   enforced floor `1.100.4` but **below** the tested/target `1.113.4`, and was
   never audited in this repo. Either bump to `1.113.4` or extend
   `tests/test_litellm_pin_advisories.py`. This is F1 and it blocks the deploy.
2. **The two LiteLLMs must not be merged.** `config/hermes_models.yaml` is
   machine-generated from `.env` by `src/hermes_models.py`; the gateway's
   `litellm_config.yaml` is hand-maintained on another host. The doc and F5 say
   so explicitly, because conflating them is the easy mistake.

## Why it is not pushed

The sandbox's GitHub App installation has **`contents:write` on `dionysus` only**.
Every other repository returns `403 Resource not accessible by integration` for a
branch write — verified for `odysseus-fork-but-api-dev`, `koboldcpp`,
`nh-dw-2.0`, `gifscythe` and `skills-repo`. Issue writes *are* permitted, so
**issue #36** was opened on the target repo describing the change:

<https://github.com/freeforall1932-design/odysseus-fork-but-api-dev/issues/36>

## How to apply it

```bash
git clone https://github.com/freeforall1932-design/odysseus-fork-but-api-dev.git
cd odysseus-fork-but-api-dev
git checkout -b docs/oracle-a1-litellm-gateway
git apply /path/to/workbench/projects/litellm-gateway/odysseus/oracle-a1-litellm-gateway.patch
git commit -am "docs: capture the standalone Oracle A1 LiteLLM gateway (Track F)"
```

The patch was verified to apply cleanly to the `main` tip (`683ddbc`) and to
reproduce all four files byte-identically.
