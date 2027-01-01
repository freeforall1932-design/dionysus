# Kazusa owner runbook

**Authoritative plan:** Google Drive [`KAZUSA_PLAN.md`](https://docs.google.com/document/d/1Zg3jdFp7wki7LlnDILwAM8k3xsuCBzS4/edit)
(Dec 31, 2026). This runbook is the operator's guide for the Dionysus-side
prototype; `WORKLIST.md` tracks open work. Do not treat `FACILITATION_PLAN.md`
as current (archived Dec 29 snapshot).

## 1. Prerequisites (owner machine)

- **Node 24.16+** for the pinned upstream Kazusa app (`nodejs.org`; the sandbox
  has Node 22 and cannot fetch Node 24, so upstream exact-lock verification is
  an owner-machine gate). The Dionysus `overlay/` and `story-overlay/` run on
  Node 22+.
- **Python 3.11+** (stdlib only) for `adapter/`.
- `git` with access to `github.com/f1yingbanana/kazusa.git`.

## 2. Bootstrap and offline checks

```sh
bash workbench/projects/kazusa/scripts/bootstrap.sh   # submodule + overlay deps + checks
make -C workbench/projects/kazusa check               # run all offline checks only
```

`bootstrap.sh` fetches **both** Kazusa checkouts and installs the harness:

| Path | What it is | Status |
|---|---|---|
| `fork/` | **the reference**: your whole `kazusa-fork` at `6dfdbc2b057a`, gitignored | the app you run; §8 is written against it |
| `upstream/` | submodule `f1yingbanana/kazusa@158ef704…` | arrival snapshot only; its viewer model is older |

Then it runs `npm ci` in `overlay/` and `make check` (Python adapter tests, TS
typecheck + vitest, story-overlay strip-types tests, smoke-mock tests). Current
offline baseline: **117 Python (19 skipped in this sandbox) +
65 TS + 68 story-overlay + 6 smoke-mock + 15 quest-bench**, `tsc --noEmit` clean. CI runs
`.github/workflows/kazusa.yml` (harness) and
`.github/workflows/kazusa-fork-gate.yml` (the fork itself).

**The one gate this sandbox cannot pass:** the fork's own `npm ci`, because
`openclaw` in its lock is a GitHub release tarball and this sandbox's egress
allowlist blocks `release-assets.githubusercontent.com`. Two places can fetch
it and both test the **whole** repo, not pieces:

1. GitHub Actions `kazusa-fork-gate` job `full-repo-docker` — builds the repo's
   own `Dockerfile` (whose `npm ci` gets the tarball), runs its
   `scripts/verify-image.sh` (setup guide, starter world, Gateway ready,
   read-only image) and the whole vitest suite **inside that image**.
2. Your machine: `cd fork && npm ci --no-audit --no-fund && npm test`.

A registry-substitute install once reached 2861 passed / 3 skipped / 1
expected-fail, but that is **not** exact-lock certification — the lock install
is what counts.

## 3. Keys and secrets

Copy `.env.example` to `.env` (gitignored) or export variables directly.
Adapter-only variables are also listed in `adapter/.env.example`.

- **Local primary:** `KAZUSA_LLM_LOCAL_BASE_URL` / `_API_KEY` / `_MODEL`
  (e.g. Ollama at `http://localhost:11434/v1`).
- **Owned cloud fallback:** `KAZUSA_LLM_CLOUD_BASE_URL` / `_API_KEY` / `_MODEL`
  — one explicitly owned project/key only.
- **Adapter server auth:** `KAZUSA_ADAPTER_TOKEN` — required when
  `adapter/server.py` binds beyond loopback; requests without the bearer token
  get 401.
- **Overlay A/B:** `GEMINI_API_KEY` for live candidates; `--mock` needs no key.
- **Cloudflare pool entries:** `default_pool()` contains a literal
  `{account_id}` placeholder in two URLs. Substitute `CLOUDFLARE_ACCOUNT_ID`
  (or build a custom `RouterConfig`) before calling them; as shipped they
  cannot be called.

Never commit keys, `.env`, `slots.json`, `usage.json`, `pool-data/`, or
`*.state`. `adapter/.gitignore` and `overlay/.gitignore` cover these.

## 4. "Thinking at once" sizing (concurrency)

Kazusa's *Thinking at once* budget = **Σ `conc` of the active tier 0/1 lanes**
in `adapter/router.py` (`ProviderSpec.conc` 2–4 per lane). The router also
enforces a global in-flight cap, token-bucket RPM, and daily/weekly token
budgets, waiting up to `max_wait` then raising `RateLimited`.

- **Start at 8 concurrent brains.** `complete_many(jobs, max_workers=8)`
  processes cross-character jobs in order with per-job failure isolation.
  Concurrency is a *burst ceiling*, not a daily call rate: 8 saturated brains
  at ~10s/turn would be 48 calls/min (69,120/day), while the tiered cast
  (8–20 active + 40–80 periodic) averages ~48–260 calls/day. The binding
  constraint is bursts — stagger `next_wake` so a burst stays under the lane's
  declared rpm (`npc-sim` 15 rpm, shared Gemini tier 60 rpm). See
  `workbench/research/c1-c2-300-character-capacity-and-decision-2027-01-01.md`.
- Raise `max_concurrent` only if the queue actually builds, after logging real
  cache-hit %. The 80% cache assumption drives the $19–$140/mo estimate and is
  **unmeasured**.
- One key per provider; never multiple accounts on the same provider. Stick a
  character to its home lane between turns; switch only at turn boundaries and
  keep the model family.
- DeepSeek tool loops: turn 1 returns `tool_calls`; turn 2 must include the
  tool result with `thinking: "disabled"` (DeepSeek rejects turn 2 otherwise).
  See `adapter/tests/test_contract.py`.
- Persist pacing counters with `Router(..., state_path="...")` so a restart
  doesn't reset weekly buckets (e.g. dl.new Monday 00:00 UTC).

## 5. Default pool and verification status

`default_pool()` in `adapter/router.py` is refreshed (2027-01-01) from the
Drive Jan 1 provider exports and `router.mjs` PRESETS:

| Host | Refill | Notes | Status |
|---|---|---|---|
| Google AI Studio, Groq, ModelScope, AMD, Requesty, Heli, AIHubMix, SEA-LION, Zro, CheapLLM, Token Harbor | daily/rolling | original pool | directory-sourced; live-check before production |
| dl.new | weekly Mon 00:00 UTC, 10M tokens | `weekly_tokens=10_000_000`, `https://api.dl.new/v1` | `unverified=True` |
| Vaaya | daily midnight IST, 200K tokens | `https://vaaya.ai/api/llm/v1`, `:free` models only | `unverified=True` |
| OrcaRouter | daily 00:00 UTC, 50 req | `https://api.orcarouter.ai/v1` | `unverified=True` |
| Openference | daily (`resets_at` in 429) | `https://api.openference.com/v1` | `unverified=True` |
| UnoRouter | unpublished | `https://api.unorouter.com/v1` | `unverified=True` |
| MegaSeek | advertised "100M/day" | **test with a throwaway key before relying** | `unverified=True` |
| Cloudflare (×2) | daily 00:00 UTC, 10K Neurons | literal `{account_id}` placeholder | must substitute before use |

Drive best picks **kept out** of `default_pool()` until base URLs / personal
limits are verified: **Munito AI** (1M/day, phone required), **Inferaft**
(10M/day promo ends Jan 8, 2027; 4M/5h then standard), **AetherComputee**
(50M/month + 5M daily claim), **SuperToken** (200M/day shared by all users).
Non-refillable emergency reserves (Fireworks, Baseten, Scaleway, 100milionseek)
are deliberately excluded from the refillable pool. Free-tier limits change
without notice; keep private code and customer data off hosts whose terms you
have not read.

**Bootstrap probe (rule 1 of Odysseus `docs/FREE_TIER_LLM_POOL.md`):** before
trusting any `unverified=True` lane, run the offline self-test and then probe
with real keys on the owner machine:

```sh
python3 scripts/free_lane_probe.py --demo                            # offline, no keys
export KAZUSA_DLNEW_DEEPSEEK_KEY=...   # KAZUSA_<SLUG>_KEY per slot (see .env.example)
python3 scripts/free_lane_probe.py --only-unverified --out pool-probe.json
```

For each provider the probe does `GET /models` (confirm the slug exists) and one
1-token `POST /chat/completions`, recording status, latency, and observed
`x-ratelimit-*` / `Retry-After` / `resets_at` headers. Keys are masked in output
(`…1234`), `pool-probe.json` is gitignored, and `{account_id}` Cloudflare URLs
are skipped unless `--account-id` is passed. Observed limits are starting points
for lane config, not entitlements to spend up to blindly.

## 9. Owner-machine gate checklist (what can be automated)

One command shows what is ready and prints the exact next command for each
blocked gate — no secret values are ever read or printed:

```sh
python3 scripts/owner_gates.py              # local preflight + next commands
python3 scripts/owner_gates.py --demo       # offline synthetic demo
python3 scripts/owner_gates.py --json       # machine-readable
python3 scripts/owner_gates.py --run-probe  # opt-in LIVE provider calls (G4)
```

| Gate | Task | Automated? |
|---|---|---|
| G0 Kazusa offline suites, G1 upstream pin + Node check | baseline / B1 check | **Yes** — run locally; exact `npm ci` + `npm test` also runs on GitHub Actions (`kazusa-fork-gate`, Node 24.24.0) |
| G2 free-lane probe (`free_lane_probe.py`) | A2 | **Yes, opt-in** with `--run-probe` once `KAZUSA_<SLUG>_KEY` vars are exported |
| G3 public viewer 403 matrix + owner HMAC sign-in | B2 | **Yes, HTTP layer**: `node scripts/public_view_smoke.mjs --base <url> --token "$OPENCLAW_GATEWAY_TOKEN"` (also runs in `kazusa-fork-gate` with a synthetic token); `watch-view` visual/browser step stays manual |
| G4 koboldcpp `--jinjatools` / batching | B3 | Needs GGUF + GPU choice |
| G5 authoritative-world decision | C2 | Human decision — recommendation in `workbench/research/c1-c2-300-character-capacity-and-decision-2027-01-01.md` §4 |

Oracle A1 / image digest pinning are **not** Kazusa harness gates; they belong to
`workbench/projects/litellm-gateway/` (`tools/pin_digests.py`, `docs/ROTATION.md`).

## 6. Token estimator convention (unified)

Python (`adapter/llm.py`) and TypeScript (`overlay/src/context/budget.ts`) use
one estimator: `ceil(len(text) / 4)`, with `0` for empty text and a minimum of
`1` token for non-empty text. Request-level estimates also cover **multimodal
content** (serialized JSON) and **tool definitions** (`json.dumps(tools)` /
`JSON.stringify(tools)`), so budget gating bounds the entire prompt. The
provider still enforces the true count; this is only a pre-call gate. The
external Drive `router.mjs` uses `byteLength(JSON.stringify([messages, tools]))/4`
and will be aligned when ported into the repo.

## 7. Live smoke test (owner machine, after keys are set)

```sh
# 1. Offline baseline first
make -C workbench/projects/kazusa check

# 2. Start the local model (e.g. Ollama), then launch the Python adapter
cd workbench/projects/kazusa
python3 -m adapter.server --host 127.0.0.1 --port 8788

# 3. Minimal OpenAI-compatible request (loopback needs no token)
curl -s http://127.0.0.1:8788/v1/chat/completions \
  -H 'content-type: application/json' \
  -d '{"model":"default","messages":[{"role":"user","content":"Say hello."}]}'

# 4. Non-loopback bind requires KAZUSA_ADAPTER_TOKEN and the bearer header
```

## 8. Public live-view link (shareable, viewer-only)

**The link to share with outside people is Kazusa's public frontend — not a
koboldcpp URL.** Koboldcpp has no read-only view link: `http://localhost:5001`,
the URL printed by `Remote-Link.cmd`, and the Colab tunnel in
`workbench/projects/kobold-cli/` all open KoboldAI Lite (full chat/edit),
and `--multiplayer` shares a writable story. Do not share those.

### 8.1 What you run (your fork, not the pinned snapshot)

The app you actually run is `freeforall1932-design/kazusa-fork`, checked out at
`workbench/projects/kazusa/fork/` (gitignored). Everything below was read from
that checkout at `6dfdbc2b057a` inside this session, so it is **[verified]** on
the source, not on a live browser.

**World lore is a separate input.** The Kazusa engine repository contains its
runtime, a small ARONA starter, and test fixtures; it does not own the selected
world's cast, map, wiki, or memories. Those come from the world's own repository
or downloaded world package. For actual Kazusa-fork testing, record the world
repository URL and exact tag/commit and use that package's wiki and workspaces
as the lore source of truth. Do not treat the Dionysus overlay's fictional
Abydos miniature as canonical lore or as the actual Kazusa runtime. The public
Kivotos world contains Abydos material, but the OpenRP registry checked on
2027-01-01 had no standalone Abydos entry.

### Real harness + Kivotos miniature

No new Kazusa feature is needed to import another world's lore. Kazusa already
accepts `package.json`, `shared/`, and `workspaces/` from an external world
repository. The pinned fork's `scripts/world.mjs clone` command also supports a
registry page, which imports the **exact commit** named by that registry entry
and verifies the release files before checking out `play`.

After bootstrapping the fork and running `npm ci` in it on the owner machine:

```sh
# Prepare the real harness with the complete Kivotos package (about 447 MB).
bash workbench/projects/kazusa/scripts/kivotos_miniature.sh

# Or prepare it and start the Kazusa app:
bash workbench/projects/kazusa/scripts/kivotos_miniature.sh --run
```

The launcher pins the harness to `6dfdbc2b057aedb3cd97a135a773835aff70c3f1`
and the world to `v1.0.0` / `949b60d7e7d6dfd042f0e0dc69cadae3b49adf5f` from
`https://openrp.ai/breados17/cute-and-funny-world-of-kivotos`. It refuses to
replace an already-configured world and verifies the imported `play` commit and
origin. The world remains in the gitignored `fork/apps/kazusa/world/` checkout;
it is not vendored into Dionysus. During setup, choose a small active cast;
the complete world package remains available without activating every character.
This is the real Kazusa runtime plus real Kivotos lore, not the offline `overlay`
miniature. The launcher was added as a Dionysus-side convenience; Kazusa itself
was not changed.

### Compact quest test bench

The [Quest Test Bench](quest-bench/README.md) is a small offline web UI for an
authored Abydos test quest. Its Quest tab exposes step-by-step instructions, its
action form and quick buttons feed a raw action log, and its Test list tab
evaluates ordered objectives with evidence IDs. Its Event log also accepts
full-text conversation/task/runtime events through `POST /api/events`, keeps them
in memory and `.state/events.jsonl`, and includes them in JSON export.
`npm run import-session` imports prior handoff/worklist tasks without duplicates.
Arena chat and live Kazusa events still require a connector or real adapter; the
bench does not claim to observe them automatically. It uses real Kivotos IDs and
the pinned world source, but it is not an official story quest.

The runtime audit found no dedicated Kazusa quest/mission or quest-result API
in the reviewed tree. Existing timeline/SSE/recorder modules do not provide a
turnkey normalized user-action log. The bench therefore logs UI/API actions;
capturing arbitrary live-game actions still requires an adapter that translates
Kazusa events into its action schema. Do not describe this as live-runtime
validation.

```sh
cd workbench/projects/kazusa/fork
npm run public                                   # KAZUSA_AUTH_MODE=public, KAZUSA_OWNER_SIGN_IN=1, serves :3000
cloudflared tunnel --url http://localhost:3000   # prints https://<id>.trycloudflare.com
```

Then sign in **once** at that URL before you share it: paste
`OPENCLAW_GATEWAY_TOKEN` (from the setup/`.env`) — the browser turns it into an
HMAC cookie and keeps the token out of the address bar. After that the
`watch-view` UI is what outside people see.

### 8.2 Who can do what

The fork's model is **private by default at every layer**:

| Who opens the link | Role | Capabilities |
|---|---|---|
| A stranger (no cookie) | none until you let them in | `GET /kazusa/access` answers **401** (`PrivateWorldError`, "This world is private.") for every route. They cannot send, move, or pause anything. |
| Someone you added in Settings → Access | `visitor` if the member's role is `view`, `collaborator` if `play` | `visitor` is **`observe` only**; `play`/`manage` routes return **403**. The server clamps the role; an asserted role header is ignored. |
| You (owner) | `owner` | Full `observe` + `play` + `manage`. |

**The shareable live-view link, precisely:** the tunnel URL above. Do **not**
hand out `/#code=<code>` or `/#owner=<token>` — those are *entry* links
(`apps/web/features/setup/enter.ts` reads `#code=`/`#owner=` from the fragment)
and will sign the recipient in. `POST /sign-in` also returns a cookie, so keep
it owner-side.

Opening the world (`Settings → Access → public`, or
`POST /access {public: true}`) is what makes a stranger a `visitor` with
`observe` only instead of 401. `POST /access` and `GET /access` are
owner-only (`requireMaintainer`).

### 8.3 The security boundary (asserted by `test_public_view_contract.py`)

| Invariant | Where the fork enforces it |
|---|---|
| `visitor: ["observe"]`, `owner: ["observe","play","manage"]` | `packages/client/src/access.ts` |
| Unknown `KAZUSA_AUTH_MODE` fails closed (no owner fallback) | `parseAuthMode`, same file |
| Public world starts private; `access.json` read per request | `apps/web/lib/auth/world-access.ts` (`PRIVATE`) |
| `private` ⇒ 401 unless the request is the host's (`vouched`/bearer) | `apps/web/lib/auth/access.ts` |
| One sign-in door: `POST /sign-in {code}` → 204 for owner's token or a member's code | `apps/web/app/sign-in/route.ts` |
| Host endpoint `POST /owner` is host-only (no `Origin`, 204), never a browser path | `apps/web/app/owner/route.ts` + `signInRefused` |
| Cookie is `kazusa_owner=<issued>.<hmac>` — timestamp + HMAC, **never the token** | `apps/web/lib/auth/owner-session.ts` |
| Cookie is `HttpOnly`, `SameSite=Lax`, `Secure` behind a tunnel | `apps/web/lib/auth/cookies.ts` |
| Watchers get only `observed` SSE events; `player: null` | `apps/kazusa/plugins/kazusa/src/messaging/http.ts` (`watchesOnly`) |

The pinned submodule (`upstream/`, `158ef704…`) is the **older** generation:
`POST /owner` there takes the token from a browser and answers 200 + Access
JSON, and the cookie is `SameSite=Strict`. That is why the smoke test fails if
run against it — see §8.4.

### 8.4 Verify it yourself (no browser, no secrets in output)

```sh
# the HTTP security matrix, against your own running server or the tunnel
node scripts/public_view_smoke.mjs \
  --base http://127.0.0.1:3000 --token "$OPENCLAW_GATEWAY_TOKEN" --open-world --json
```

`--open-world` flips `POST /access {public:true}`, proves a stranger then sees
`visitor` + `["observe"]` only and is still 403 on `/kazusa/send`, and restores
your previous setting. Omit it to check the private world only. The same matrix
runs in CI (`.github/workflows/kazusa-fork-gate.yml`, B2b) against a built fork
with a synthetic token, no tunnel and no secrets.

The Gateway stays on `127.0.0.1:18789` and koboldcpp stays on `127.0.0.1:5001`;
the tunnel exposes **only** the Next frontend on `:3000`, so neither the Gateway
token nor provider keys nor koboldcpp are reachable from the shared link. In
Docker/`--container` mode (`Dockerfile` `EXPOSE 3000`), put a TLS reverse proxy
or tunnel in front of `:3000` with the same `KAZUSA_AUTH_MODE=public` and
`KAZUSA_OWNER_SIGN_IN=1` settings. There is no `trusted-proxy` mode in the fork
(`AuthModeSchema` is `["local","public"]` only), so nothing can assert an owner
role from a proxy header.
