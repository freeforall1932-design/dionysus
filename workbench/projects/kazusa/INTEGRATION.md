# Using the Dionysus Kazusa folder with your `kazusa-fork`

**Status:** integration guide, no fork checkout or live test performed here.
Grounded in `git` state, GitHub API reads on 2027-01-01, and pinned source files;
anything unmeasured is marked **[unverified]**.

## 1. The repo topology (important — the fork is *not* dumped here)

| Place | What it actually is |
|---|---|
| `workbench/projects/kazusa/` (this folder, in `dionysus`) | **Dionysus-side harness**: Python `adapter/`, TS `overlay/`, `story-overlay/`, `scripts/`, `RUNBOOK.md`, `.env.example`, `Makefile`, docs. Standalone prototype + contract checks; **not** a copy of the Kazusa application. |
| `workbench/projects/kazusa/upstream/` | Git submodule pinned to **`f1yingbanana/kazusa@158ef70454b8beaa323fa1bcc02884b465de5d8a`** (Apache-2.0, direct upstream — not your fork). Used only as a read-only contract reference for `RUNBOOK.md` §8 and `test_public_view_contract.py`. |
| `https://github.com/freeforall1932-design/kazusa-fork` | **Your Kazusa fork** (`main`, mirror of `f1yingbanana/kazusa`, 0 owner commits as of the last audit). Current head `032a046aab61` ("Let players say what their character is doing (#283)"), **50 commits ahead** of our pinned `158ef704`, 0 behind. This is where the real Kazusa app runs. |

So there are **two separate codebases**: the harness here and the app in
`kazusa-fork`. The harness is not currently wired into the fork; it was built
against a pinned upstream snapshot and verified offline.

## 2. Recommended flow (matches C2 Option A: Kazusa authoritative)

Do **not** copy `adapter/` into `kazusa-fork`. Use the harness for what it is
good at (free-lane probing, owner-gate checklist, pacing research, runbooks),
and run the authoritative world + public viewer from `kazusa-fork`.

### Step 1 — Harness checks (works now, offline)

```sh
bash workbench/projects/kazusa/scripts/bootstrap.sh     # submodule pin + overlay npm ci + make check
make -C workbench/projects/kazusa check                 # 94 Python / 50 TS / 68 story-overlay
python3 workbench/projects/kazusa/scripts/owner_gates.py --demo
python3 workbench/projects/kazusa/scripts/owner_gates.py
```

### Step 2 — Your `kazusa-fork` (owner machine, Node 24.16+ or 26.1+)

```sh
git clone https://github.com/freeforall1932-design/kazusa-fork.git
cd kazusa-fork
node -v                       # must be 24.16+ (24.x) or 26.1+; scripts/dev.mjs enforces this
npm ci --no-audit --no-fund   # exact lock install; blocked in this sandbox by openclaw tarball TLS
npm run typecheck             # tsc -p apps/kazusa/plugins/kazusa && ...custom-providers
npm test                      # vitest run --config ./vitest.config.ts
npm run lint
```

Those scripts are read from `kazusa-fork`'s `package.json` on 2027-01-01.
Pass counts are **[unverified]** — never run in this sandbox.

### Step 3 — Wire the LLM lane, then share the viewer

`kazusa-fork`'s custom provider layer
(`apps/kazusa/plugins/kazusa/src/providers/custom.ts`) stores an
OpenAI-compatible provider's `address`, `models`, and key on the owner's auth
profile **[documented]** — that is the hook for either:
- local koboldcpp: `http://127.0.0.1:5001/v1` (with `--password`, `--adminpassword`, `--cors-origin`), or
- the Oracle A1 LiteLLM gateway once B4 is deployed (OpenAI-compatible `/v1` with a virtual key from `deploy/virtual_keys.json`).

Then the shareable viewer link is **Kazusa's own public mode**, not a custom relay:

```sh
npm run public                                  # KAZUSA_AUTH_MODE=public, KAZUSA_OWNER_SIGN_IN=1
cloudflared tunnel --url http://localhost:3000  # share https://<id>.trycloudflare.com
```

Visitor = `observe` only; owner signs in with `OPENCLAW_GATEWAY_TOKEN`;
Gateway `:18789` and koboldcpp `:5001` stay loopback. See `RUNBOOK.md` §8 and
`test_public_view_contract.py` for the exact security invariants.

**Drift warning:** our 7 `test_public_view_contract.py` checks are pinned to
`f1yingbanana/kazusa@158ef704`. They intentionally fail if the pin moves; if
you decide to track `kazusa-fork@032a046` here instead, re-verify those 7
invariants on the new commit before updating `PIN` (50 upstream commits may have
changed auth/viewer/SSE code).

## 3. If you actually want the harness *inside* `kazusa-fork` (Option B)

Only do this if you intend to make the Dionysus Python adapter authoritative
(C2 Option B, currently **not recommended** — it duplicates upstream auth/viewer
and needs a fourth rotation engine to be useful). Export just this folder onto a
feature branch of `kazusa-fork`, without the `upstream/` submodule gitlink:

```sh
# from the dionysus checkout, on branch arena/b480f341-dionysus
git archive --format=tar HEAD workbench/projects/kazusa \
  | tar -x -C /tmp/kz-export
rm -rf /tmp/kz-export/workbench/projects/kazusa/upstream

cd /path/to/kazusa-fork
git checkout -b dionysus-harness
mkdir -p tools
cp -r /tmp/kz-export/workbench/projects/kazusa tools/dionysus-harness
git add tools/dionysus-harness && git commit -m "Stage Dionysus Kazusa harness"
```

Then run `make -C tools/dionysus-harness check` inside the fork. Note that
`test_public_view_contract.py` skips its upstream checks unless `upstream/` is
initialized, so add a separate pin check if you run it this way.

## 4. What cannot be automated (and owner actions)

| Gate | Why it can't be fully automated here | What you must do | Could it be automated? |
|---|---|---|---|
| **B1** exact `npm ci` + Node 24 | Sandbox has Node 22.22.3; `openclaw` release tarball fails TLS here | Install Node 24.16+, run `npm ci` in `kazusa-fork` | **Yes** with a Node version manager + CI runner on your machine; scripted command already in `owner_gates.py` G2 |
| **A2** live lane probe | Needs your real `KAZUSA_<SLUG>_KEY` secrets; no provider call has ever been made | Export keys, run `free_lane_probe.py --demo` then `--only-unverified --out pool-probe.json` | **Yes, already scripted** (`owner_gates.py --run-probe`) |
| **A4** 4 image digest pins + `cosign` | `ghcr.io` / Docker Hub unreachable from sandbox; no digests fabricated | On a machine with registry access, run `docker buildx imagetools inspect` + `cosign verify` per `litellm-gateway/docs/ROTATION.md` step 0, edit 4 `image:` lines, re-run lint | **Yes** — a small stdlib/bash script could resolve digests and rewrite `docker-compose.yml` deterministically, with `--check` mode; needs registry access |
| **B2** public viewer smoke | Needs real browser, tunnel, and owner token | `npm run public` + `cloudflared`, confirm visitor sees observe-only, `play`/`manage` 403, `watch-view` follow-a-character, owner HMAC sign-in | **Partly** — `curl` can automate the 403 matrix + SSE observed-event filter once the tunnel is up; visual `watch-view` and sign-in flow need Playwright (see §5) |
| **B3** koboldcpp lane | Needs a GGUF file and a GPU; batching depends on tool-call shape of your turns | Choose GGUF + GPU, launch with `--jinjatools`, poll `/api/extra/perf` under load, check whether `--parallelrequests` batches or serializes | **Partly** — launch flags and `/api/extra/perf` polling are scriptable; choosing GGUF/quant for your VRAM and judging output quality is human |
| **B4** Oracle A1 LiteLLM deploy | Needs Oracle account, VM, Docker, provider keys, off-VM backup storage | Provision VM, Postgres 16, split Redis, virtual keys, daily `pg_dump`, off-host `LITELLM_SALT_KEY`; keep separate from embedded Hermes Lite router (F5) | **Mostly** — OCI CLI + Terraform + `docker compose` + cron `pg_dump` can automate it; account setup, secrets, and budget approval cannot |
| **C2** authoritative world | Product/architecture decision, not a check | Confirm Option A (upstream Kazusa Gateway authoritative) or explicitly choose Option B | **No** — needs your decision; `owner_gates.py` G8 records it via `KAZUSA_AUTHORITATIVE_WORLD` |
| **C1** `next_wake` implementation | Design sketched, but needs C2 + measured lane limits before coding | Approve §4 of `c1-c2-300-character-capacity-and-decision-2027-01-01.md`, then B1/A2/B3 | **No decision, but the implementation itself is testable offline** (§5.5 acceptance tests) |

## 5. Ideas if you want to automate the remaining gates

1. **Playwright B2 smoke (`G5`)** — start `npm run public` + `cloudflared`, open the
   tunnel URL in a fresh context (no cookie), assert: `/api/events` SSE yields
   only `observed` events, write routes return 403, `watch-view` follows a
   character; then paste `OPENCLAW_GATEWAY_TOKEN` in Settings, assert owner
   HMAC cookie appears and `play`/`manage` succeed. Fully repeatable on your
   machine; needs `cloudflared` + Playwright browsers.
2. **Digest-pin + verify (`G3`)** — loop over the 4 `image:` lines in
   `deploy/docker-compose.yml`, resolve `docker buildx imagetools inspect`,
   verify `cosign verify`, rewrite `<repo>:<tag>` → `<repo>:<tag>@sha256:<digest>`,
   then run `lint_gateway.py` to prove warnings go 4 → 0. Add `--check` for CI.
3. **Koboldcpp perf loop (`G6`)** — launch with fixed flags, drive a small
   batch of Kazusa-shaped tool-call turns, sample `/api/extra/perf` queue depth
   and latency, emit a JSON verdict on whether continuous batching actually
   helped. Saves you from guessing `conc=1` vs higher.
4. **OCI A1 bootstrap (`G7`)** — Terraform/OCI CLI for the VM + Docker + compose
   + cron off-VM `pg_dump`; keep `LITELLM_SALT_KEY` in your password manager,
   never in the script.

**Not automatable by design:** choosing your GGUF/quant for available VRAM,
approving cloud spend and provider terms, and the C2 world-authority decision.
