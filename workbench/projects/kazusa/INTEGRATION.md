# Using the Dionysus Kazusa folder with your `kazusa-fork`

**Status:** integration guide. The fork now lives at `workbench/projects/kazusa/fork/` (gitignored checkout)
beside the pinned upstream submodule, local only, and its viewer
contract is guarded by tests + CI. Grounded in `git` state, GitHub API reads on
2027-01-01, and source read from both checkouts; anything unmeasured is marked
**[unverified]**.

## 1. The repo topology (important — the fork is *not* dumped here)

| Place | What it actually is |
|---|---|
| `workbench/projects/kazusa/` (this folder, in `dionysus`) | **Dionysus-side harness**: Python `adapter/`, TS `overlay/`, `story-overlay/`, `scripts/`, `RUNBOOK.md`, `.env.example`, `Makefile`, docs. Standalone prototype + contract checks; **not** a copy of the Kazusa application. |
| `workbench/projects/kazusa/fork/` | **The reference — your `kazusa-fork`, whole repo** at `6dfdbc2b057a`, cloned beside `upstream/` so the names do not collide. **Gitignored**, a local working copy, never committed to Dionysus (gitignored checkout). The contract tests, `RUNBOOK.md` §8 and the smoke are written against **this**, not the old pin. |
| `workbench/projects/kazusa/upstream/` | Git submodule pinned to **`f1yingbanana/kazusa@158ef70454b8beaa323fa1bcc02884b465de5d8a`** (Apache-2.0). Kept only as the arrival snapshot our first docs were written against; its viewer model is **older** (§1.1) and a moved pin is informational, not a failure. |
| `https://github.com/freeforall1932-design/kazusa-fork` | **Your Kazusa fork** (`main`, mirror of `f1yingbanana/kazusa`, 0 owner commits as of the last audit). Current head `6dfdbc2b057a` ("Let players say what their character is doing (#283)"), **50 commits ahead** of our pinned `158ef704`, 0 behind. This is where the real Kazusa app runs. |

So there are **two separate codebases**: the harness here and the app in
`kazusa-fork`. They are not merged; the harness is wired to the fork only by
**tests**: `test_public_view_contract.py` guards the fork's viewer contract
(set `KAZUSA_FORK_DIR`), and `public_view_smoke.mjs` checks the running server.

### 1.0 The whole repo, not bits of it

The fork is cloned **whole** and tested **whole**. `bootstrap.sh` fetches it
(`git fetch --depth 1 origin 6dfdbc2… && checkout --detach`) next to the
submodule; `make check` runs the repo's own `vitest`; CI runs
`node24-and-public-view` (full checkout, `npm ci` of every public dep, the
repo's `typecheck` / `vitest` / `lint` / `web:build`, then the B2 HTTP viewer
matrix) and **`full-repo-docker`** — the repo's own `Dockerfile`, which is the
only path whose `npm ci` also reaches the `openclaw` GitHub-release tarball, so
that job is the authoritative full-install test: `scripts/verify-image.sh` (gitignored checkout)
(setup guide, starter world, Gateway ready, read-only image, no writes outside
storage), the **whole** vitest suite inside the image (**338 test files passed,
3 failed** on 2027-01-01 — reported, not gated, since the repo has no unit-test
CI job of its own), and the B2 matrix against the real image using the Gateway
token the image's launcher generated.

What is still not runnable in *this* sandbox: the fork's `npm ci` itself (the
`openclaw` tarball lives on `release-assets.githubusercontent.com`, which this
sandbox's egress allowlist blocks; GitHub Actions runners are not blocked, and
neither is your machine). That is the only reason the local suite is the
Dionysus harness plus the repo's static guards rather than the repo's full
`npm test`.

### 1.1 The two generations differ (important)

| | pinned `upstream/` `158ef704` | your `fork/` `6dfdbc2` |
|---|---|---|
| `KAZUSA_AUTH_MODE` values | `local`, `public`, `trusted-proxy` | `local`, `public` only |
| public mode, stranger | `visitor` (`observe`) immediately | **401** — world is private until the owner opens it |
| owner sign-in | browser `POST /owner {token}` → 200 + Access JSON | `POST /sign-in {code}` → 204 (one door for owner **and** guests) |
| `POST /owner` | the browser's owner sign-in | the **hosting server's** endpoint: no `Origin`, 204 |
| letting others in | not present | `GET/POST /access` (owner only) + `#code=` entry links |
| owner cookie | `SameSite=Strict`, HMAC in `owner-session.ts` | `SameSite=Lax`, HMAC in `owner-session.ts`, helpers in `cookies.ts` |

Consequence: a smoke that expects `visitor` on `/kazusa/access` with no cookie
fails against the fork — that is exactly what B2b was doing. Run the smoke with
`--open-world` to exercise the private → public → visitor path.

## 2. Recommended flow (matches C2 Option A: Kazusa authoritative)

Do **not** copy `adapter/` into `kazusa-fork`. Use the harness for what it is
good at (free-lane probing, owner-gate checklist, pacing research, runbooks),
and run the authoritative world + public viewer from `kazusa-fork`.

### Step 1 — Harness checks (works now, offline)

```sh
bash workbench/projects/kazusa/scripts/bootstrap.sh     # submodule pin + overlay npm ci + make check
make -C workbench/projects/kazusa check                 # 117 Python / 54 TS / 68 story-overlay / 6 smoke mock
python3 workbench/projects/kazusa/scripts/owner_gates.py --demo
python3 workbench/projects/kazusa/scripts/owner_gates.py

# static viewer-contract guards; point at the fork checkout to run all of them
KAZUSA_FORK_DIR=workbench/projects/kazusa/fork \
  python3 -m unittest workbench/projects/kazusa/adapter/tests/test_public_view_contract.py -v
```

The 11 fork guards cover: private-by-default 401, one sign-in door, host-only
`/owner`, owner-only `/access`, access codes ≠ Gateway token, `visitor`
observe-only + 403 clamp, `SameSite=Lax` HMAC cookie that never holds the token,
`observed`-only SSE, and RUNBOOK §8 staying accurate. They are pinned to
**your fork** at `6dfdbc2`: a moved fork fails them on purpose — that is the
re-verify step when you push a new commit to `kazusa-fork`.

**The fork follows upstream main:** on 2027-01-01 `freeforall1932-design/kazusa-fork`
moved from `032a046aab61` to **`6dfdbc2b057a`** — the same commit as upstream
`main`, 62 commits on from the `158ef704` submodule pin. The 11 guards were
re-run against `6dfdbc2b057a` and still hold (nothing in the viewer/auth paths
changed in those 62 commits). The submodule pin is now purely historical:
`owner_gates.py` G1 FAILs on a moved fork and only *reports* the old pin.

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
you decide to track `kazusa-fork@6dfdbc2` here instead, re-verify those 7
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
| **B1** exact `npm ci` + Node 24 | Sandbox has Node 22.22.3; `openclaw` release tarball fails TLS here | Run `gh workflow run kazusa-fork-gate.yml` (Node 24.24.0 on GitHub runners), or install Node 24.16+ locally | **Yes — implemented** as `.github/workflows/kazusa-fork-gate.yml` |
| **A2** live lane probe | Needs your real `KAZUSA_<SLUG>_KEY` secrets; no provider call has ever been made | Export keys, run `free_lane_probe.py --demo` then `--only-unverified --out pool-probe.json` | **Yes, already scripted** (`owner_gates.py --run-probe`) |
| **A4** 4 image digest pins + `cosign` | `ghcr.io` / Docker Hub unreachable from sandbox; no digests fabricated | On a machine with registry access run `python3 workbench/projects/litellm-gateway/tools/pin_digests.py` | **Yes — implemented** (`--check`, `--dry-run`, resolves via `docker buildx imagetools inspect`, `cosign verify` for ghcr.io, atomic rewrite + lint) |
| **B2** public viewer smoke | Visual `watch-view` needs a real browser/world | `npm run public` + `cloudflared`, then `node scripts/public_view_smoke.mjs --base <url> --token "$OPENCLAW_GATEWAY_TOKEN"`; confirm `watch-view` follow-a-character in browser | **HTTP layer implemented** (`public_view_smoke.mjs`, 3 offline mock tests, CI job); visual browser step still manual |
| **B3** koboldcpp lane | Needs a GGUF file and a GPU; batching depends on tool-call shape of your turns | Choose GGUF + GPU, launch with `--jinjatools`, poll `/api/extra/perf` under load, check whether `--parallelrequests` batches or serializes | **Partly** — launch flags and `/api/extra/perf` polling are scriptable; choosing GGUF/quant for your VRAM and judging output quality is human |
| **B4** Oracle A1 LiteLLM deploy | Needs Oracle account, VM, Docker, provider keys, off-VM backup storage | Provision VM, Postgres 16, split Redis, virtual keys, daily `pg_dump`, off-host `LITELLM_SALT_KEY`; keep separate from embedded Hermes Lite router (F5) | **Mostly** — OCI CLI + Terraform + `docker compose` + cron `pg_dump` can automate it; account setup, secrets, and budget approval cannot |
| **C2** authoritative world | Product/architecture decision, not a check | Confirm Option A (upstream Kazusa Gateway authoritative) or explicitly choose Option B | **No** — needs your decision; `owner_gates.py` G5 records it via `KAZUSA_AUTHORITATIVE_WORLD` |
| **C1** `next_wake` implementation | Design sketched, but needs C2 + measured lane limits before coding | Approve §4 of `c1-c2-300-character-capacity-and-decision-2027-01-01.md`, then B1/A2/B3 | **No decision, but the implementation itself is testable offline** (§5.5 acceptance tests) |

## 5. Ideas if you want to automate the remaining gates

1. **Playwright B2 visual follow-up (optional)** — HTTP matrix is already automated by `public_view_smoke.mjs`; add Playwright only for `watch-view` follow-a-character:
   tunnel URL in a fresh context (no cookie), assert: `/api/events` SSE yields
   only `observed` events, write routes return 403, `watch-view` follows a
   character; then paste `OPENCLAW_GATEWAY_TOKEN` in Settings, assert owner
   HMAC cookie appears and `play`/`manage` succeed. Fully repeatable on your
   machine; needs `cloudflared` + Playwright browsers.
2. **Digest-pin + verify (`A4`)** — *implemented* in `litellm-gateway/tools/pin_digests.py` (6 offline tests, `--check` / `--dry-run` / atomic rewrite / lint).
3. **Koboldcpp perf loop (`G6`)** — launch with fixed flags, drive a small
   batch of Kazusa-shaped tool-call turns, sample `/api/extra/perf` queue depth
   and latency, emit a JSON verdict on whether continuous batching actually
   helped. Saves you from guessing `conc=1` vs higher.
4. **OCI A1 bootstrap (`G7`)** — Terraform/OCI CLI for the VM + Docker + compose
   + cron off-VM `pg_dump`; keep `LITELLM_SALT_KEY` in your password manager,
   never in the script.

**Not automatable by design:** choosing your GGUF/quant for available VRAM,
approving cloud spend and provider terms, and the C2 world-authority decision.
