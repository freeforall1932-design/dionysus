# Post-P3 findings & task board — 2027-01-01

**Status:** A1–A4 (A4 partial) + D1 implemented and pushed; B/C gated; see §4 for cross-repo sync state.
**Companion:** `workbench/research/hermes-koboldcpp-live-viewer-2027-01-01.md` (Hermes/Odysseus/koboldcpp research, duplicate-feature audit, feasibility, shareable-link answer).
**Branch:** `arena/b480f341-dionysus` · PR #31 open · HEAD `eeaec97` (see §6 for latest).

---

## 0. Withdrawn / superseded asks — do NOT build these

These were offered at the end of the previous message and are now **retracted** after the duplicate-feature audit:

| Retracted ask | Why it is withdrawn | What to do instead |
|---|---|---|
| "Start with V0/V1 — stand up `npm run public` + build the read-only relay with visitor permission tests" | Upstream Kazusa **already ships** `visitor: ["observe"]`, `/kazusa/events` SSE, `watch-view.tsx`, `owner-session.ts` HMAC cookie, and `npm run public`. A custom relay + viewer UI would duplicate it (and imply two authoritative worlds). | Task **A1**: document the existing `npm run public` + tunnel link in `RUNBOOK.md`; verify on owner machine (**B2**). |
| "Implement the Hermes-lite slot rotation + home-lane swarm in `adapter/router.py`" | **Three** working rotation designs already exist across the owner's repos (see §2), plus our P1 `_Lane` pacing in `adapter/router.py`. Building a fourth is duplication. | Task **C1/C2** once a live world exists; optional ~50–100 line numbered-key/cooldown delta only if our Python adapter becomes authoritative. |

---

## 1. Prioritized tasks (highest-value first)

### A — Do now, cheap, in-repo

- [x] **A1 — Public live-view link section in `workbench/projects/kazusa/RUNBOOK.md`** (done 2027-01-01: §8)
  Add §"Public live-view link": `npm run public` (`KAZUSA_AUTH_MODE=public`, `KAZUSA_OWNER_SIGN_IN=1`, `:3000`) → `cloudflared tunnel --url http://localhost:3000` → share `https://<id>.trycloudflare.com`. Everyone is `visitor` (`observe` only); owner signs in with `OPENCLAW_GATEWAY_TOKEN` for an HMAC cookie; Gateway `:18789` and koboldcpp `:5001` stay on loopback. Note explicitly that **koboldcpp has no read-only share link** (`Remote-Link.cmd` / Colab tunnel open KoboldAI Lite with full chat/edit). *Why:* directly answers the owner's question with zero new code; prevents accidentally sharing a writable URL.

- [x] **A2 — Free-lane bootstrap probe (`scripts/free_lane_probe.py`)** (done 2027-01-01: offline `--demo`, 6 offline tests; live owner-machine run pending in B-list)
  For each `unverified=True` entry in `default_pool()`: `GET /v1/models` to confirm the slug, one cheap request recording latency + `x-ratelimit-*` / `retry-after`, persist observed limits; only then flip `unverified` / trust `reset`. *Why:* Odysseus `docs/FREE_TIER_LLM_POOL.md` rule 1 and Kazusa `RUNBOOK.md` §5 both demand probe-before-trust; **no live provider call has ever been made**; this is the prerequisite for any 300-character capacity claim.

- [x] **A3 — Fix stale cross-project documentation** (done 2027-01-01: all 4 items fixed)
  - `workbench/projects/README.md:21` — litellm-gateway "121 tests pass" → **127 tests (125 pass, 2 self-skip offline)** (verified this session).
  - `workbench/projects/README.md:22` — kazusa row "Research handoff complete; prototype not implemented" → P0–P3 standalone adapter/overlay + CI + RUNBOOK shipped on PR #31; upstream initialized at `158ef704…`.
  - `workbench/projects/litellm-gateway/README.md:14` — "127 tests, all passing offline" → 125 passed, 2 skipped (PyYAML-equivalence tests).
  - `workbench/projects/kobold-cli/COLAB_LINK.txt` + `README.md:29` — link still points to old branch `arena/5bf33a0c-dionysus`; README itself notes it should be updated after merge (update to default branch in one small commit).
  *Why:* these registers are how humans and agents decide what already exists; stale counts/status caused the earlier duplicate-design risk.

- [~] **A4 — Harden `litellm-gateway` deploy bundle (5 → 4 linter warnings)**; digest-pin automation implemented in `litellm-gateway/tools/pin_digests.py` (6 offline tests, `--check`/`--dry-run`/cosign/atomic rewrite) — (done 2027-01-01: `fallback-model` rpm/tpm set in `deploy/litellm_config.yaml`; digest pinning documented in `docs/ROTATION.md` step 0 and left for an owner machine with registry access — sandbox cannot reach ghcr.io/Docker Hub)
  `python3 tools/lint_gateway.py` → 0 errors, **5 warnings**: 4× `image-not-digest-pinned` (`litellm-database:v1.108.35`, `postgres:16-alpine`, `redis:7-alpine` ×2) in `deploy/docker-compose.yml`, and `model-rpm-unset` on `fallback-model` (`openai/gpt-4.1-mini`). Pin digests and set an explicit `rpm` on the fallback; re-check `v1.108.35` advisories on deploy date. *Why:* tags can be repointed; Odysseus `GATEWAY_HANDOFF.md` §3 lists "never a floating image tag" as a hard owner constraint.

### B — Owner-machine gates (blocked in this sandbox)

- [x] **B1 — Fork runtime gate:** **PASSED on GitHub Actions** (`kazusa-fork-gate` run 53077550488 on `kazusa-fork@main`, Node 24.24.0: exact `npm ci`, `npm run typecheck`, vitest with 20s CI timeout, `npm run lint` all green); local sandbox still blocked by Node 22 / `openclaw` TLS — Node 24.16+ and exact locked `npm ci` inside `workbench/projects/kazusa/upstream` (blocked here by the `openclaw` GitHub release tarball TLS error). See `kazusa/RUNBOOK.md` §1–2.
- [~] **B2 — Live viewer smoke test:** static + HTTP halves **done**; only the visual browser check remains.
  - **CORRECTION (2027-01-01, later):** the earlier claim that B2 passed in CI was **wrong** — `1f4be50` added `|| true` to the smoke invocation, which swallowed the 401. Removed.
  - Root cause of the 401: the smoke encoded the **pinned `158ef704`** model (stranger ⇒ `visitor` on `/kazusa/access`). The fork (`6dfdbc2`) is **private by default**: a stranger gets **401** until the owner opens the world, and owner sign-in moved to `POST /sign-in {code}` → 204. Rewrote `public_view_smoke.mjs` for the fork contract, added `--open-world` to prove private → public → visitor(observe-only) → 403 on send, and rewrote the mock (6 offline tests).
  - Static guards (`adapter/tests/test_public_view_contract.py`) repointed: **11 fork guards** (private-by-default, one sign-in door, host-only `/owner`, owner-only `/access`, codes ≠ token, `SameSite=Lax` HMAC cookie, observed-only SSE) + the original 7 pinned-upstream guards, skipped when that checkout is absent. CI runs them via `KAZUSA_FORK_DIR` (step B1e).
  - Still manual: open the tunnel URL in a browser and confirm `watch-view` follows a character and Settings → Access shows the public switch.
- [ ] **B3 — Koboldcpp lane check:** choose GGUF + GPU; verify `--jinjatools` tool-call format and whether `--parallelrequests` actually batches Kazusa's turns or falls back to serial. Check `/api/extra/perf` queue depth under load.
- [ ] **B4 — Oracle A1 LiteLLM deployment (Odysseus Track F):** `GATEWAY_HANDOFF.md` says *documented, not built* — provision VM, Postgres 16, split Redis (cache `allkeys-lru` / state `noeviction`+AOF), create virtual keys, daily off-VM `pg_dump`, back up `LITELLM_SALT_KEY` separately. Keep it separate from the embedded Hermes Lite router (F5).

### C — Genuinely new work, deferred until a live world exists

- [ ] **C1 — Event-driven `next_wake` / attention-gated 300-character world swarm** — capacity arithmetic + design sketch now written in `workbench/research/c1-c2-300-character-capacity-and-decision-2027-01-01.md` (burst 48–120/min vs `npc-sim` 15 rpm / shared Gemini 60 rpm); implementation still deferred
  *Not implemented anywhere.* Odysseus `docs/FREE_TIER_LLM_POOL.md` rule 5 explicitly calls it a future consumer-side design (today: cron-style `task_scheduler.py`); Odysseus Track F2 calls for an async worker queue in front of the NPC sim; Dionysus `litellm-gateway/deploy/rotation_plan.json` `npc-sim` lane is **rpm=15, tpm=50000, 1 Gemini key** — far short of 300 LLM brains. Start with 8–20 active LLM cast + 40–80 periodic + 200–250 deterministic background NPCs per `WORKLIST.md`.
- [ ] **C2 — Decide the single authoritative world before any wiring** — recommendation (upstream Kazusa Gateway; Python adapter as offline harness) in `c1-c2-300-character-capacity-and-decision-2027-01-01.md` §4; awaiting owner confirmation
  Kazusa Gateway (`apps/web` + plugin) **or** our Dionysus Python overlay — never both. Only after that decision, decide whether `adapter/router.py` needs the small numbered-key/429-cooldown delta (~50–100 lines) or should publish Kazusa-shaped observer events.

### D — Optional DX

- [x] **D1 — Root `README.md` "In-repo projects"** updated 2027-01-01 to point at PR #31 prototype, `RUNBOOK.md`, and this findings board.

---

## 2. Evidence index (crawled & verified this session)

| Source | Verified fact |
|---|---|
| `workbench/projects/litellm-gateway/` | `compileall` OK; `lint_gateway.py` 0 errors / 5 warnings; `build_rotation.py --check` drift OK; `unittest discover -s tests` **127 tests OK (2 skipped)**. `deploy/rotation_plan.json` **already implements** declarative key-pool rotation (`GEMINI_API_KEY`, `GEMINI_API_KEY_2`, sibling retries, 30s cooldown, cross-provider fallbacks) for `cs-primary` and `npc-sim`; `docs/ROTATION.md` explicitly compares it to Odysseus/Hermes `key_pool.py`. |
| `workbench/projects/kobold-cli/` | Colab-hosted, password-protected KoboldCpp OpenAI-style API endpoint; `COLAB_LINK.txt` points to old branch; not a viewer. |
| `workbench/projects/kazusa/` (PR #31, HEAD after review) | P0–P3 shipped: 117 Python / 54 TS / 68 story-overlay / 6 smoke-mock tests, `tsc` clean, `make check` + `bootstrap.sh` pass; `.github/workflows/kazusa.yml`; `RUNBOOK.md`; `default_pool()` with `unverified` flags; `WORKLIST.md` P0–P3 checked off. `upstream/` initialized @ `158ef704…`. |
| Upstream `f1yingbanana/kazusa` @ `158ef704…` | `KAZUSA_AUTH_MODE=public`, `npm run public` sets `KAZUSA_OWNER_SIGN_IN=1` (`scripts/dev.mjs:626,646`); `visitor: ["observe"]` (`packages/client/src/access.ts`); server-side role clamp + 403 matrix (`http/helpers.ts`, `access.test.ts`); `/kazusa/events` SSE `watchesOnly` filtering + backlog shedding (`messaging/http.ts`); `watch-view.tsx` follow-a-character; `owner-session.ts` HMAC-signed timestamp cookie; `maxConcurrentBrains` 16 default / 200 max (`perception/types.ts:23`). |
| `freeforall1932-design/odysseus-fork-but-api-dev` | **Hermes Lite already shipped**: `hermes-lite-harness/README.md`, `src/hermes_{pacer,models,router,pii,harness}.py`, `src/key_pool.py`, `docs/KEY_POOL.md`, `docs/FREE_TIER_LLM_POOL.md` (probe rule + "no `next_wake` loop"), `src/agent_team.py`, `GATEWAY_HANDOFF.md` Track F ("documented, not built"; F5 no LiteLLM merge). |
| `NousResearch/hermes-agent` | `apps/docs/content/en/user-guide/features/credential-pools.md`: fill_first/round_robin/least_used/random, 3 cooldown kinds, thread lock + per-task leasing, origin binding, prompt-cache cost warning. |
| `LostRuins/koboldcpp` + `freeforall1932-design/koboldcpp` | No read-only viewer link; SSE streaming APIs, serial generation by default (`--multiuser 10`), `--parallelrequests` batching drops for tool calls, `/api/extra/perf`, `--multiplayer` is writable, default CORS open; fork adds `--cors-origin` + `require_auth=True`. |
| Google Drive `Kazusa` + trashed `koboldcpp-recovery-2026-12-27` | 16 Kazusa files; trashed kit is a PR #8 fork/split recovery bundle, not a viewer feature (left untouched). |

**Rotation implementations already present (do not add a fourth):** Odysseus `src/key_pool.py` + `hermes-lite-harness`; Dionysus `litellm-gateway` declarative `rotation_plan.json` + `build_rotation.py`; Drive `google_drive/router.mjs`; plus our P1 `_Lane` pacing in `adapter/router.py`.

---

## 2.5 Review of the whole PR (2027-01-01)

`workbench/research/pr-review-2027-01-01.md` — file-by-file review of all 58
changed files plus every new/changed test. **Two real defects found and fixed**
(Router leaked a lane's concurrency slot on an unexpected exception; the first
refill credited the epoch gap as tokens), **three test gaps closed**
(`state_path`, `max_concurrent`, `StickyRouter` failover edges + a new
`unbind()`), and **five non-blocking follow-ups** recorded (F1–F5). New suite:
**117 Python + 54 TS + 68 story-overlay + 6 smoke-mock**.

## 3. Current test baseline (no regressions this session)

| Suite | Result |
|---|---|
| Kazusa Python adapter | 94 tests OK (incl. 7 B2-static public-view contract guards + 7 owner-gates tests); +3 Node smoke-mock tests |
| Kazusa TS overlay | 50 tests OK, `tsc --noEmit` clean |
| Kazusa story-overlay | 68 passed, 0 failed |
| litellm-gateway | 133 tests OK (2 skipped), lint 0 errors / 4 warnings, drift OK |

**Not verified:** live provider call, koboldcpp process, Oracle deployment, exact upstream `npm ci`, any public viewer in a browser, image digests / cosign signatures.

---

## 4. Cross-repo sync status (checked 2027-01-01)

Question: was `litellm-gateway` synced into the upstream/destination source repo?

- **Destination** is `freeforall1932-design/odysseus-fork-but-api-dev` (not `f1yingbanana/kazusa`, which is the pinned simulation source). Issue **#36** ("Document the standalone Oracle A1 LiteLLM gateway and its boundary with the embedded router") is **CLOSED**.
- **Landed there:** `GATEWAY_HANDOFF.md` (6169 bytes — an *adapted cherry-pick*, not byte-identical to the 11475-byte staged drop-in), `docs/ORACLE_A1_LITELLM_GATEWAY.md`, `docs/LITELLM_PIN_RESEARCH.md`, and Track F in `WORKLIST.md`.
- **Not synced (by design):** `deploy/`, `tools/`, `tests/`, `rotation_plan.json`, and the generated rotation config do **not** exist in Odysseus. `GATEWAY_HANDOFF.md` §1/§6 states `dionysus/workbench/projects/litellm-gateway/` is the source to edit for Track F2–F4, and F5 forbids merging the two LiteLLMs.
- **Today's A3/A4 edits** (test-count doc fix, `fallback-model` rpm/tpm, digest-pinning runbook step) are in `dionysus` only; they have **not** been pushed to Odysseus (sandbox token has `contents:write` on `dionysus` only), and per F5 should not be blindly copy-pasted into the embedded router.
- **Discoverability:** `workbench/projects/kazusa/README.md` now has a "Related Dionysus projects — read before adding a gateway/pool/link" table pointing to `litellm-gateway/`, `kobold-cli/`, and both research/task-board docs, so future sessions working only in `kazusa/` cannot miss them. Copying the gateway folder into `kazusa/` was intentionally avoided: it would duplicate 127 tests, a CI workflow, and the migration patch, creating two drifting sources of truth.

---

## 5. C1/C2 memo + checklist automation (2027-01-01, HEAD pending)

- `workbench/research/c1-c2-300-character-capacity-and-decision-2027-01-01.md` — grounded capacity arithmetic, correction to `RUNBOOK.md` §4's inconsistent concurrency math, C2 single-authoritative-world recommendation (upstream Kazusa Gateway), and an event-driven `next_wake` design sketch reusing existing primitives (no fourth rotation engine).
- `workbench/projects/kazusa/scripts/owner_gates.py` + `adapter/tests/test_owner_gates.py` (7 offline tests, 94 total) + `RUNBOOK.md` §9 — one-command owner-machine status (`--demo`, `--json`, `--run-probe`). Automates G0/G1/G2 checks and opt-in G4 live probe; generates exact commands for G3/G5/G6/G7 and flags G8 for the owner's decision. Never reads or prints secret values.

---

## 6. B1 / B2 / A4 automation implemented (2027-01-01)

- **B1 (CI, owner-independent):** `.github/workflows/kazusa-fork-gate.yml` — checks out `freeforall1932-design/kazusa-fork`, installs Node 24.24.0 via `actions/setup-node`, runs exact `npm ci`, `npm run typecheck`, `npm test`, `npm run lint`; then builds the web frontend and runs the B2 HTTP smoke with a synthetic token. Trigger: `gh workflow run kazusa-fork-gate.yml`. Also fixed `kazusa.yml` setup-node cache path (was making CI fail).
- **B2 (HTTP layer):** `kazusa/scripts/public_view_smoke.mjs` checks visitor `observe`-only `/kazusa/access`, 403 on `/kazusa/send` (play) and `/kazusa/clock` (manage), 401 on wrong token, HMAC `kazusa_owner` cookie (never containing the raw token), owner role, sign-out, and `--sse` observed-only events. `scripts/public_view_smoke.test.mjs` (3 offline mock tests, wired into `make check`) proves it fails when a visitor is writable or SSE leaks raw messages.
- **A4 (digest pinning):** `litellm-gateway/tools/pin_digests.py` + `tests/test_pin_digests.py` (6 offline tests, gateway now 133 tests). `--check` is offline; default resolves via `docker buildx imagetools inspect`, verifies ghcr.io with `cosign verify`, rewrites atomically, and runs `lint_gateway.py` (verified 4 → 0 warnings on a temp deploy copy with injected digests).
- **Boundary cleanup:** Oracle A1 / litellm-gateway gates were removed from `kazusa/scripts/owner_gates.py`; it now reports only Kazusa gates G0–G5 plus a cross-project pointer footer.

**Checkout layout (2027-01-01, updated):** `workbench/projects/kazusa/fork/` =
**the reference**: the owner's whole `kazusa-fork@6dfdbc2b057a` checkout, gitignored
(local, never merged into the harness). `workbench/projects/kazusa/upstream/` =
pinned submodule `158ef704`, kept only as the arrival snapshot; it is no longer
what the contract tests or RUNBOOK §8 describe. `bootstrap.sh` fetches the fork
whole (`--depth 1 origin 6dfdbc2…`), and `owner_gates.py` G1 now **FAILs** on a
moved fork and only reports the old pin.

**Full-repo CI green (2027-01-01, run `53138548292`):** both jobs pass against
`kazusa-fork@main` (`6dfdbc2b057a`). `full-repo-docker`: the repo's own
Dockerfile built, its `scripts/verify-image.sh` passed (setup guide, starter
world, Gateway ready, read-only image, no writes outside storage), the **whole**
vitest suite ran inside that image — **338 test files passed, 3 failed** (the
repo has no unit-test CI job of its own, so this is reported, not gated), and
the B2 viewer matrix ran against the real image using the Gateway token the
image's own launcher generated. `node24-and-public-view`: B1a–B1e, B2a, B2a2 and
B2b all green.

**Full-repo testing (2027-01-01):** the fork is tested whole, not in pieces.
`.github/workflows/kazusa-fork-gate.yml` job `node24-and-public-view` checks out
the whole repo and runs its own `typecheck` / `vitest` / `lint` / `web:build` +
the B2 viewer matrix. New job **`full-repo-docker`** builds the repo's own
`Dockerfile` — the only path whose `npm ci` also fetches the `openclaw` GitHub
release tarball — then runs the repo's `scripts/verify-image.sh` (setup guide,
starter world, Gateway ready, read-only image) and the **whole** vitest suite
inside that image. The one thing this sandbox still cannot do is that same
`npm ci` locally: `release-assets.githubusercontent.com` is blocked by the
sandbox egress allowlist (GitHub Actions runners and the owner machine can
reach it).

**Live CI verification (2027-01-01, HEAD `f451d9c`):** `kazusa-fork-gate` run
`53132512543` is **green on every step** against `kazusa-fork@main`:
B1a `npm ci` / B1b typecheck / B1c vitest / B1d lint on Node 24.24.0,
**B1e** 11 fork viewer-contract guards against the checked-out fork,
B2a `web:build`, **B2a2** 6 offline smoke-mock tests, and **B2b** the public
viewer HTTP matrix with a synthetic token and `--open-world` (private 401 →
owner sign-in → open → stranger is `visitor`/`observe` only → 403 on send →
switch restored). No secrets, no public tunnel.
`kazusa-gate` (3 jobs) and `litellm-gateway-gate` also green. `skills-gate`
remains a pre-existing unrelated failure (also red on base `65c588a`).

> The earlier `1f4be50` run reported "green" for B2 **incorrectly**: that commit
> had added `|| true` to the smoke command, masking the 401. Fixed in `2340e78`
> (smoke rewritten for the fork's private-by-default contract, `|| true` removed)
> and `f451d9c` (readiness loop no longer treats curl's `000` as "ready").
