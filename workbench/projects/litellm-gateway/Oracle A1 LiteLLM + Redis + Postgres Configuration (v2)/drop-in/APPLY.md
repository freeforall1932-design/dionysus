# Drop-in for `freeforall1932-design/odysseus-fork-but-api-dev` — the standalone gateway

Built 2026-12-25 against odysseus `main` tip `683ddbc`. **The branch was not pushed**
— the sandbox's GitHub App installation has `contents:write` on `dionysus` only, and
every other repository answers `403 Resource not accessible by integration` for a
branch write. Issue writes *are* permitted, so the design is filed as **issue #36**:
<https://github.com/freeforall1932-design/odysseus-fork-but-api-dev/issues/36>

## Apply

Route A — patch (keeps the commit message):

```sh
git clone https://github.com/freeforall1932-design/odysseus-fork-but-api-dev.git
cd odysseus-fork-but-api-dev
git checkout -b docs/oracle-a1-litellm-gateway
git config user.name  "freeforall1932-design"
git config user.email "freeforall1932-design@users.noreply.github.com"
git am ../oracle-a1-litellm-gateway.patch
```

Route B — copy the files (same result, new commit message):

```sh
git clone https://github.com/freeforall1932-design/odysseus-fork-but-api-dev.git
cd odysseus-fork-but-api-dev
git checkout -b docs/oracle-a1-litellm-gateway
cp <this folder>/odysseus-fork-but-api-dev/docs/ORACLE_A1_LITELLM_GATEWAY.md docs/
cp <this folder>/odysseus-fork-but-api-dev/docs/LITELLM_PIN_RESEARCH.md    docs/
cp <this folder>/odysseus-fork-but-api-dev/GATEWAY_HANDOFF.md              GATEWAY_HANDOFF.md
cp <this folder>/odysseus-fork-but-api-dev/README.md                       README.md
cp <this folder>/odysseus-fork-but-api-dev/WORKLIST.md                     WORKLIST.md
git add -A && git commit -m "docs: capture the standalone Oracle A1 LiteLLM gateway (Track F)"
```

Note the direction of the three copies: `README.md`, `WORKLIST.md` and
`docs/LITELLM_PIN_RESEARCH.md` are **whole-file replacements** of the existing files,
not patches. `docs/ORACLE_A1_LITELLM_GATEWAY.md` and `GATEWAY_HANDOFF.md` are new.
Routes A and B produce byte-identical trees — verified against the rebuilt clone.

`MANIFEST.sha256` hashes every file in `odysseus-fork-but-api-dev/`; run
`sha256sum -c` from inside that folder to verify the copy.

## What lands

| Destination path | State | What it is |
|---|---|---|
| `docs/ORACLE_A1_LITELLM_GATEWAY.md` | **new** | the deployment design: isolation boundary, split Redis, pin reconciliation, queueing and ops, the captured `litellm_config.yaml`, consumers, pre-deploy checklist |
| `GATEWAY_HANDOFF.md` | **new** | **start here** — the pickup brief for a fresh agent session: what was prepared, what was not done, what to do next, what must not be claimed as verified |
| `WORKLIST.md` | **replaced** | adds **Track F** — F1 pin, F2 deploy, F3 worker queue, F4 consumers, F5 the no-merge guard — pointing at `GATEWAY_HANDOFF.md` as the entry point |
| `docs/LITELLM_PIN_RESEARCH.md` | **replaced** | adds one paragraph pointing at the second LiteLLM and explaining why the limit-handling layering inverts there |
| `README.md` | **replaced** | two added nav links — the gateway design doc and the handoff |

`GATEWAY_HANDOFF.md` is reachable from both of this repository's usual entry points:
the README nav, and the first line of `WORKLIST.md` **Track F**. It adds no new
task — it sequences the existing F1–F5 items and states the acceptance line for each.

`SESSION_HANDOFF.md` is deliberately **not** modified. It is a living document
rewritten every session, so replacing it wholesale would risk discarding newer
work. Its blob is unchanged between the base this patch was built on and current
`main`, so the patch applies cleanly to either.

## The two findings that shaped the change

Both came from reading the repository, not from the configuration document.

1. **The pin conflicts.** The captured image tag `v1.108.35` sits **above** this
   repo's enforced floor (`1.100.4`) but **below** its tested/target version
   (`1.113.4`), and was never audited here. Track F1 makes resolving it a blocking
   task: bump to `v1.113.4`, or audit `v1.108.35` in
   `tests/test_litellm_pin_advisories.py`. The Oct 21, 2026 incident is why the
   `cosign` verification of the exact digest is on the checklist.
2. **The two LiteLLMs must never be merged.** `config/hermes_models.yaml` is generated
   from `.env` by `src/hermes_models.py`; the gateway's `litellm_config.yaml` is
   hand-maintained on another host. The doc and task F5 both say so explicitly,
   because conflating them is the easy mistake.

## What changes in the repository's behaviour

**Nothing.** Five markdown files. No runtime code, no configuration, no dependency and
no test changes. The embedded router, the key pool, the pacer and the council are all
untouched — the gateway is a separate deployment on a separate host.

## Verified before shipping

- Fresh clone of `main` (`683ddbc`) + `git am` of `oracle-a1-litellm-gateway.patch` →
  clean apply, commit message preserved, all five files byte-identical to
  `MANIFEST.sha256`.
- The same patch also applies cleanly to the current `main` tip (`e5238b9`), because
  the three replaced files are byte-identical at both commits. Both bases were
  verified by a real fetch + `git am` + a byte-for-byte comparison against the
  drop-in folder.
- Route B (copy the files) produces the same five files, byte-identical.
- The repository's own doc guard (`tests/test_frontend_architecture_doc_links.py`)
  only scans `docs/frontend-architecture/`, so the new document is not in its scope;
  the orphan-asset guard (`tests/test_docs_no_orphan_images.py`) only covers
  `website/` and `assets/branding/`, and the new document contains no images.

## Not done here — the owner decides

- **No app/runtime validation was performed.** The change is documentation and a
  worklist, and the PR body states that gap explicitly.
- **Nothing is deployed.** No Oracle instance, no Docker daemon, no provider key and
  no LiteLLM process ran. The stack has never been started, so no claim is made that
  it boots or that the virtual-key endpoints behave as documented.
- **The model slugs, the advisory counts for `v1.108.35` and the Oct 21, 2026 incident
  scope are dated vendor facts** and need re-checking on the deploy date.
- **No CI ran on the target repository**, because the branch could not be pushed.
