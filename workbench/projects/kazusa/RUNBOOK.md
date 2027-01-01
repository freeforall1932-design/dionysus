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

`bootstrap.sh` initializes `upstream/` at the pinned revision
`158ef70454b8beaa323fa1bcc02884b465de5d8a`, runs `npm ci` in `overlay/`, then
runs `make check` (Python adapter tests, TS typecheck + vitest, story-overlay
strip-types tests). Current offline baseline: **74 Python + 50 TS + 68
story-overlay tests**, `tsc --noEmit` clean. CI runs the same three jobs via
`.github/workflows/kazusa.yml`.

**Known upstream gate:** exact locked `npm ci` inside `upstream/apps/kazusa`
is blocked in this sandbox because `openclaw` is a direct GitHub release
tarball (`UNABLE_TO_VERIFY_LEAF_SIGNATURE`). The last registry-substitute
checkpoint reached 2861 passed / 3 skipped / 1 expected-fail (6 failures
confined to `apps/web` UI assertions); it is **not** exact-lock certification.
Run the exact lock install on the owner machine.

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

From the pinned upstream checkout (`workbench/projects/kazusa/upstream/`,
verified at `158ef704…` in `scripts/dev.mjs:11-20,626,646`,
`apps/web/lib/auth/owner-session.ts`, `packages/client/src/access.ts`,
`apps/web/features/world/watch-view.tsx`):

```sh
cd workbench/projects/kazusa/upstream
npm run public                                   # KAZUSA_AUTH_MODE=public, KAZUSA_OWNER_SIGN_IN=1, serves :3000
cloudflared tunnel --url http://localhost:3000   # prints https://<id>.trycloudflare.com
```

Share **`https://<id>.trycloudflare.com`** (or your own domain via a tunnel).
What each role can do:

| Who opens the link | Role | Capabilities |
|---|---|---|
| Any outside viewer | `visitor` (`observe` only) | Look around the map, follow a character (`watch-view.tsx`: their place, current task, latest thought, active huddle, observed chats, timeline). Cannot send messages, move characters, pause the clock, or change models/keys — `play`/`manage` routes return **403**, clamped server-side even if an owner header is asserted. The operator's played-character lines are filtered out (`watchesOnly`). |
| You (owner) | sign in once from that same URL | Paste `OPENCLAW_GATEWAY_TOKEN` (from the setup/`.env`) at Settings → Connection to receive an HMAC-SHA256-signed `kazusa_owner` cookie (timestamp + signature only, never the token; 30-day max age, invalidated by rotating the token). |

The Gateway stays on `127.0.0.1:18789` and koboldcpp stays on `127.0.0.1:5001`;
the tunnel exposes **only** the Next frontend on `:3000`, so neither the Gateway
token nor provider keys nor koboldcpp are reachable from the shared link. In
Docker/`--container` mode (`Dockerfile` `EXPOSE 3000`), put a TLS reverse proxy
or tunnel in front of `:3000` with the same `KAZUSA_AUTH_MODE=public` and
`KAZUSA_OWNER_SIGN_IN=1` settings. Do not enable `trusted-proxy` role headers on
the same public origin.
