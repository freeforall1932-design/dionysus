# Prepared change — `odysseus-fork-but-api-dev`

Everything here was produced against a **fresh clone** of
`freeforall1932-design/odysseus-fork-but-api-dev` at `main` tip `683ddbc`, and **the
branch was not pushed** — the sandbox's GitHub App installation has `contents:write` on
`dionysus` only. The scratch clone is gone after the session; this folder is the
durable record, and it holds enough to rebuild the change from scratch.

| File | What it is |
|---|---|
| `oracle-a1-litellm-gateway.patch` | `git format-patch` output — applies with `git am`, so the commit message survives |
| `drop-in/odysseus-fork-but-api-dev/` | the **final-state tree**: the four files exactly as they land in the target repo, at their destination paths. Three are whole-file replacements, one is new |
| `drop-in/APPLY.md` | the apply commands, what changes, what was verified, what is left to the owner |
| `drop-in/MANIFEST.sha256` | a sha256 for every file in the tree — `sha256sum -c` from inside `drop-in/odysseus-fork-but-api-dev/` |

## The issue that stands in for the PR

Issue writes *are* permitted even though branch writes are not, so the design is filed
as **issue #36**:

<https://github.com/freeforall1932-design/odysseus-fork-but-api-dev/issues/36>

It carries the summary, the two findings that shaped the change, and the statement that
nothing is deployed.

## Rebuild it from nothing

```sh
git clone --depth 1 --branch main https://github.com/freeforall1932-design/odysseus-fork-but-api-dev.git /tmp/od
cd /tmp/od
git checkout -b docs/oracle-a1-litellm-gateway
git config user.name  "freeforall1932-design"
git config user.email "freeforall1932-design@users.noreply.github.com"
git am <path>/oracle-a1-litellm-gateway.patch
```

That reproduces the branch exactly. The tree in `drop-in/odysseus-fork-but-api-dev/` is
the same thing if you would rather copy the files than apply a patch.

## The change in one line

Adds `docs/ORACLE_A1_LITELLM_GATEWAY.md` — the deployment design for the owner's
standalone LiteLLM gateway — and records the open decisions as **Track F** in
`WORKLIST.md`, with a pointer from `docs/LITELLM_PIN_RESEARCH.md` and a nav link in
`README.md`. Four markdown files; no runtime code, no configuration, no dependency.

## The two findings that shaped it

Both came from reading the target repository, not from the configuration document:

1. **The pin conflicts.** The captured image tag `v1.108.35` sits **above** this repo's
   enforced floor (`1.100.4`) but **below** its tested/target version (`1.113.4`), and
   was never audited here. Track F1 makes resolving it a blocking task.
2. **The two LiteLLMs must never be merged.** `config/hermes_models.yaml` is generated
   from `.env` by `src/hermes_models.py`; the gateway's `litellm_config.yaml` is
   hand-maintained on a different host. Task F5 is the standing guard.

## What is not done here

Nothing was deployed — no Oracle instance, no Docker daemon, no provider key, no
LiteLLM process — and the target repository's CI has not seen the change. No
app/runtime validation was performed; the change says so.
