# Hermes-style API slots + 300-character swarm + live viewer website

**Date:** 2027-01-01 · **Status:** research & design (no implementation yet)
**Scope:** what could actually be crawled/read in this session. Anything unverified is marked.

---

## 0. Crawl boundary — what we know and what we don't

Allowed/crawled this session:

| Source | What was read | Key facts extracted |
|---|---|---|
| `NousResearch/hermes-agent` (GitHub API + docs) | `apps/docs/content/en/user-guide/features/credential-pools.md`, `.../provider-routing.md`, file tree `agent/credential_pool/*` | credential pools, strategies, error/cooldown classification, locking/leasing, origin binding, prompt-cache warning |
| `Kame696/kame-api-rotation` (web search snippet) | README summary | simpler rotation/racing alternative for Hermes; not adopted (extra request racing) |
| `LostRuins/koboldcpp` docs (`koboldcpp.net/docs/...`, GitHub wiki/search) | Streaming and multiple users, Passwords and security, Multiplayer and server saves, KoboldAI Lite | SSE/polling APIs, `genkey`, `--multiuser`, `--parallelrequests`, `--multiplayer`, password/admin-password, CORS open by default |
| `freeforall1932-design/koboldcpp` (`concedo`, GitHub API) | `UPSTREAM-SYNC-RULES.md`, `README.md` `--cors-origin` note, `koboldcpp.py` auth/CORS lines | fork hardening: `--cors-origin`, `header_password_matches(..., require_auth=True)` for privileged routes |
| Pinned upstream `f1yingbanana/kazusa` @ `158ef704…` (local `workbench/projects/kazusa/upstream/`) | `packages/client/src/access.ts`, `apps/kazusa/plugins/kazusa/src/http/helpers.ts`, `.../messaging/http.ts`, `.../realtime.ts`, `.../index.ts`, `apps/web/lib/auth/{access,owner-session}.ts`, `apps/web/lib/live/realtime-provider.tsx`, `apps/web/features/world/watch-view.tsx`, `scripts/dev.mjs`, `apps/web/.env.example`, perception slots | **the original repo already has a public read-only live viewer** (`visitor` role, `/kazusa/events` SSE, watch-view, signed owner cookie) |
| Google Drive `Kazusa` folder + `koboldcpp-recovery-2026-12-27` (trashed) | 16 Kazusa files (previous session), `00-READ-ME-FIRST.txt` | home-lane/pool plan, free-host research; trashed folder is a koboldcpp fork/split recovery kit, unrelated to live viewer |
| Repo `workbench/projects/kazusa/` (P0–P3, PR #31) | `adapter/router.py`, `adapter/llm.py`, `adapter/server.py`, `RUNBOOK.md`, `WORKLIST.md` | existing pacing lanes, `complete_many`, `state_path`, `thinking: disabled`, unified token estimator |

**Not verified / not crawled:** live provider quota claims (directory-sourced, `unverified=True` in our pool); actual GPU throughput for a 300-character world; exact token-stream behavior of a specific GGUF model under `--parallelrequests` on the owner's hardware; Drive `maybe.md` middle section was truncated by the connector. No live provider call or koboldcpp process was run in this session.

---

## 1. How Hermes "files for the API slot"

Reference: [credential-pools.md](https://github.com/NousResearch/hermes-agent/blob/main/apps/docs/content/en/user-guide/features/credential-pools.md) ([id=5](https://github.com/NousResearch/hermes-agent/blob/main/website/docs/user-guide/features/credential-pools.md) in search results; current path in `main` is `apps/docs/content/en/user-guide/features/`), [provider-routing.md](https://github.com/NousResearch/hermes-agent/blob/main/apps/docs/content/en/user-guide/features/provider-routing.md), and `agent/credential_pool/{pool,selection,entries,providers,seeding,model_cooldowns}.py`.

**Core model:** one *pool per provider*, holding many credentials (API keys or OAuth logins). Pools are tried first; `fallback_model` (cross-provider) activates **only after all keys in the pool are exhausted**.

**Selection strategies** (`credential_pool_strategies` in `config.yaml`): `fill_first` (default, priority order), `round_robin`, `least_used`, `random`. Every successful selection increments `request_count` (in memory, flushed on the next pool write — no disk write per selection).

**Error/cooldown decision tree** (this is the valuable part):

| Signal | Hermes behavior | Cooldown |
|---|---|---|
| 429 transient (plain throttle) | retry same key **once**, then rotate | 30s → 2m → 5m escalating; resets after 15m calm |
| 429 plan/usage limit, `RESOURCE_EXHAUSTED` | rotate immediately, no retry | until `Retry-After` / `X-RateLimit-Reset` / `resets_at` / text like "try again in 2h" |
| 402 billing | rotate immediately | 1h |
| 401 auth expired | try OAuth refresh first; rotate if it fails | 5m |
| 400 model entitlement | bench key **for that model only** | until reset/re-login |
| HTTP 200 with `status: failed` | classify embedded error text (quota/billing/auth → rotate; content policy → don't) | by kind |
| all keys exhausted | fall through to `fallback_model` | — |

Three cooldown *kinds* are persisted in `~/.hermes/auth.json` so a restart or second process honors the same timer: **reset given** (provider timestamp), **allowance spent** (1h default), **throttle** (escalating short). `has_retried_429` clears on every success.

**Concurrency & safety:**
- `threading.Lock` around all pool mutations (`select`, `mark_exhausted_and_rotate`, `try_refresh_current`, `mark_used`).
- **Per-task credential leasing** when `delegate_task` spawns subagents, so concurrent children don't fight over rotation.
- Cross-process file lock on `auth.json` serializes OAuth refresh; lock losers adopt the rotated token instead of recording a credential failure.
- **Origin binding:** a pooled key is bound to the endpoint's origin (scheme/host/port) and is never sent to a different provider address; secrets from env/vault references stay reference-only at the `auth.json` boundary.
- **Auto-discovery:** env vars plus numbered siblings (`OPENROUTER_API_KEY`, `_2`, `_3`, …; stops at first gap) seed the pool on load, with env-sourced rows pruned on removal.
- **Session stickiness & switch-back:** a session keeps a credential until it's benched, then checks on each turn whether its original credential came back and returns to it.
- **Explicit warning:** rotating to another key resets provider-side prompt caches (full-price context re-read). Hermes therefore recommends `fill_first` / `priority` demotion for active seats rather than eager `round_robin`.

Provider routing (`provider_routing` in `config.yaml`) is a separate layer for OpenRouter sub-providers (`sort: price|throughput|latency`, `only`, `ignore`, `order`, `require_parameters`, `data_collection`, per-model overrides) — useful reference but not needed for our own pools.

---

## 2. Simpler auto-rotation + swarm for 300+ characters

### 2.1 What to keep and what to drop

Hermes solves *interactive coding-agent sessions with OAuth subscriptions, CLI logins, and 82-provider error dialects*. For a 300-character simulation we do **not** need OAuth refresh, CLI-agent rows, per-model entitlement benches, racing duplicate requests, or interactive `hermes auth` wizards. Keep only the four mechanically essential ideas:

1. **One slot = one usable API address** `(name, base_url, key_env, model, caps, reset, tier)`, with numbered env siblings (`PROVIDER_KEY`, `PROVIDER_KEY_2`, …) auto-discovered.
2. **Least-used / fill-first selection + cooldown-until-reset**, classifying only three cases: provider-given reset time, quota spent (default 1h or next daily/weekly reset), transient throttle (short escalating backoff, retry same slot once).
3. **Thread-safe leasing + origin binding**: never send a slot's key to another `base_url`; a character holds its slot across turns (home lane) and only rotates between turns.
4. **Pool exhaustion → next tier / `RateLimited`**, never a silent stall.

### 2.2 Slot design mapped onto code we already have

Our `workbench/projects/kazusa/adapter/router.py` (P1) already implements `_Lane` (token bucket RPM, per-lane `conc`, daily `rpd`/`tpd`, weekly `weekly_tokens`, cooldown `_cool`), `complete_many()` with a thread pool, `max_wait`, and `state_path` persistence. `ProviderSpec` already has `reset` and `unverified` fields (P3). So the simplified version is an *extension*, not a rewrite:

```
Slot = ProviderSpec + key_env (optional) + tier (0 main / 1 buffer / 2 reserve) + home_affinity
Pool = dict[provider_name, list[Slot]]   # numbered keys expand to N slots on one endpoint
```

- **Auto-rotation:** on `429`/`402`/quota-shaped `200`, parse `Retry-After` / `resets_at` / `X-RateLimit-Reset` / prose; set `lane.cool_until` (we already parse HTTP dates with wall clock from P0); try the next least-used ready slot in the same tier; only on all-exhausted step down a tier or return `RateLimited(soonest_reset)`.
- **Sticky home lane:** `character_id → slot_name` in the same `state_path` JSON (or SQLite WAL per Drive `KAZUSA_PLAN.md`), reassigned only at turn boundaries when the home slot is cooling or overloaded; switch only within the same model family (Gemma/Qwen small tier vs DeepSeek big tier) so prompt caches survive.
- **Swarm scheduler:** a single global tick loop over the character roster that skips unchanged/background characters (already the design in `WORKLIST.md` parallelism plan; upstream Kazusa has perception coalescing + `maxConcurrentBrains` default 16, max 200 in `apps/kazusa/plugins/kazusa/src/perception/types.ts:23`). `complete_many(jobs, max_workers=8)` is the existing batching primitive; feed it only the *active* turn-ready characters, not all 300 every tick.

### 2.3 Sizing 300+ characters honestly

Kazusa's research conclusion (in `README.md` and `FACILITATION_PLAN.md`) is **local-first, small active cast + deterministic background NPCs**; 300+ LLM-driven characters every turn is neither affordable nor established. Practical tiers for 300 characters:

| Tier | Count | Brain policy | Calls/day at 1 turn/day | Notes |
|---|---|---|---|---|
| Active LLM cast | 8–20 | full perceive/decide, home lanes, small or big model | 8–20 | what viewers mostly watch |
| Periodic LLM cast | 40–80 | 1–3 turns/day, attention `DEFER` when idle (our `AttentionPolicy` already emits DEFER) | 40–240 | rotates through the same pool |
| Deterministic background | 200–250 | rule-based location/desire/task updates, **zero API calls** | 0 | still visible on the map / timeline |

So 300 characters ≠ 300 concurrent LLM calls. With 8–16 concurrent brains (`maxConcurrentBrains` default 16 upstream; start at 8 per `RUNBOOK.md`), average turn ~10s, the tier table works out to ~48–260 calls/day (≈0.03–0.18/min average), with bursts of ~3–6/min planned and 48–120/min if all 8–20 active brains wake at once (which would exceed the declared `npc-sim` 15 rpm and shared Gemini 60 rpm caps — hence the need for jittered `next_wake` staggering; see `c1-c2-300-character-capacity-and-decision-2027-01-01.md`). A single koboldcpp lane plus a handful of free/cloud slots can carry the *average* load *if* the free hosts hold their quotas. Don't assume that: `default_pool()` entries are `unverified=True` until smoke-tested.

**koboldcpp as one local lane:**
- It generates **one text request at a time**; `--multiuser 10` (default) means 1 running + 9 queued, 503 when full (`koboldcpp.net/docs/api/streaming/`).
- `--parallelrequests N` (0–32, experimental continuous batching) enables up to N plain-text requests concurrently, but disables ContextShift and falls back to serial for images, grammar, tool calls, reasoning effort, SmartCache, or draft model. Tool-call-heavy Kazusa turns will often **not** batch — so budget `conc=1` for the koboldcpp lane unless measured otherwise.
- `GET /api/extra/perf` exposes the current queue; use it to gate the swarm so we never flood it.
- Set `--password` and `--adminpassword`, bind `--host 127.0.0.1`, and set `--cors-origin <viewer-origin>` (fork hardening in `freeforall1932-design/koboldcpp`) — see §3.3.

### 2.4 Simplification summary

| Hermes mechanism | Kazusa swarm version |
|---|---|
| `auth.json` credential pool + OAuth + CLI rows | `ProviderSpec` + numbered env keys, no OAuth/CLI |
| 4 strategies + priority demotion + per-model cooldowns | least-used / fill-first + cooldown-until-reset |
| 3 cooldown kinds + 82 provider error dialects | 3 cases (reset given / quota spent / throttle) via our existing `_retry_after` |
| `delegate_task` credential leasing + file lock | `threading.Lock` on lane state + per-character home lane (`state_path` persistence) |
| Cross-provider `fallback_model` | tier 0 → tier 1 → tier 2, then `RateLimited` |
| Prompt-cache cost warning | same: sticky home lane, rotate only between turns |

---

## 3. Website to host / "stream" what's happening live (viewer-only, you = admin)

### 3.1 What koboldcpp actually gives us (and why it is *not* the viewer)

Verified from `koboldcpp.net/docs/api/streaming/`, `/docs/api/passwords-and-security/`, `/docs/features/multiplayer-and-saves/`:

- **Generation streams (per request, not world state):**
  - KoboldAI `/api/extra/generate/stream` → SSE `event: message` + `data: {"token": ..., "finish_reason": ...}` (no `[DONE]`; last event has `finish_reason`).
  - OpenAI-compatible `/v1/chat/completions` with `"stream": true` → SSE `data:` chunks ending `data: [DONE]`.
  - Polling alternative: `POST /api/v1/generate` + `POST /api/extra/generate/check` with a unique `genkey`; `POST /api/extra/abort` with `genkey` stops only that request.
- **Multiuser queue:** `--multiuser` default 10 (1 running + 9 waiting); `--parallelrequests N` for experimental continuous batching; `GET /api/extra/perf` shows queue depth.
- **Shared multiplayer:** `--multiplayer` exposes `/api/extra/multiplayer/{status,getstory,setstory}`; KoboldAI Lite "Join Multiplayer" lets multiple people view **and edit** the same story. Server saves (`--savedatafile`, 12 slots × 10 MB) are explicitly **not private** — anyone who can connect can load/overwrite/delete them.
- **Security defaults are unsafe for public exposure:** no password by default, listens on all interfaces, **CORS allows any origin with no setting to restrict it** (upstream). Image generation and `/tts_to_audio` are not password-protected. Info GETs (`/api/extra/perf`, `/v1/models`, `/props`) are public. `.kcpps` config files contain plaintext passwords.
- **Your fork** (`freeforall1932-design/koboldcpp`, `concedo`) adds `--cors-origin <origin>` (repeatable allowlist) and `header_password_matches(..., require_auth=True)` on privileged routes — use that build, never stock upstream, if any browser crosses origins.

**Conclusion:** koboldcpp's multiplayer is *collaborative editing*, i.e. exactly the opposite of "outside users can look around, only I have admin". Do **not** expose koboldcpp ports or multiplayer endpoints to viewers. Use koboldcpp as a private inference lane behind our adapter/router, and stream **world state**, not raw generation控制权, to the public.

### 3.2 The original repo already has the live-viewer reference

This is the biggest find from crawling `workbench/projects/kazusa/upstream/`: Kazusa already implements a visitor/read-only live web experience:

- **Role model** (`packages/client/src/access.ts`): `owner: [observe, play, manage]`, `collaborator: [observe, play]`, `visitor: [observe]`. Every plugin route has an explicit `RoutePolicy` in `KAZUSA_ROUTES` (e.g. `events`, `characters`, `chats`, `observe/chats`, `observe/messages`, `timeline`, `locations`, `places`, `stats`, `brain/trace`, `wiki` = `observe`; `send`, `move`, `player`, `clock`, `models`, `providers/*` = `play`/`manage`).
- **Server-side enforcement** (`apps/kazusa/plugins/kazusa/src/http/helpers.ts`): `createRouteRegistrar` checks `hasPermission(role, policy.permission)` before calling the handler; `mode === "public"` **clamps every role to `visitor`** even if an owner header is asserted; `access.test.ts` asserts every visitor write/admin read returns 403 without invoking the handler.
- **SSE event stream** (`.../messaging/http.ts`, `.../realtime.ts`): `GET /kazusa/events` is an `observe` route. It subscribes *before* taking the snapshot and buffers events during the race; `KazusaRealtimeBroadcaster` fans out clock ticks, journal, status, location, typing, observed messages, etc. Backpressure: if `res.writableLength > MAX_STREAM_BACKLOG_BYTES`, drop the slow client so it reconnects and catches up instead of holding unbounded memory.
- **Privacy from the owner's play** (`watchesOnly(role)` in `helpers.ts` and `.../messaging/http.ts`): the operator's played character's chats are **not** exposed as the viewer's own; lines involving the played user are filtered out, and non-user messages arrive as `type: "observed"` events. `worldConfigOf` passes a `visitorNote` to visitors; `useCharacterStatus` etc. feed watch mode.
- **Interactive "look around" UI** (`apps/web/features/world/watch-view.tsx`):
  - `followedTalk()` finds the active `huddle` a character is in (`own` vs `observed`), so viewers see the conversation a character is currently in.
  - `AloneScene()` shows the character in their current place (or "on the way"), their `status.task.description` ("what they are doing"), and their latest `monologue` thought (`task.started` / `task.delayed` journal events), plus a SceneView backdrop and cast.
  - `apps/web/lib/live/realtime-provider.tsx`: one SSE connection per scope; `OBSERVER_EVENTS = [status, journal, clock, desires, stats, location, places, observed]` fan out into the live store; exponential reconnect 1s→15s; `JOURNAL_RECENT_LIMIT = 200`; `seenMessages` capped at 1000; `connected` event triggers snapshot reconciliation.
  - Related features: `apps/web/features/world/map/`, `whos-where.tsx`, `features/characters/right-now.tsx`, `features/chats/brain-activity.tsx`, `features/timeline/`, `lib/source/observe/`.
- **Owner-only admin on a public deploy:** `npm run public` → `scripts/dev.mjs --public` sets `KAZUSA_AUTH_MODE=public`, `KAZUSA_OWNER_SIGN_IN=1` (line 626). `apps/web/lib/auth/owner-session.ts`: everyone reads as `visitor`; pasting the Gateway token grants an HMAC-SHA256-signed cookie (`kazusa_owner`, 30-day max age) whose value is **only a timestamp + signature, never the token**; rotating the token signs everyone out. `app/owner/route.ts` enforces `mode === "public" && ownerSignInEnabled()`.
- **Auth modes** (`apps/web/lib/auth/access.ts`): `local` (zero-login owner), `public` (visitor + signed owner cookie), `trusted-proxy` (timing-safe `x-kazusa-proxy-secret`, `x-kazusa-world-id`, delegated `x-kazusa-role` restricted to `owner`/`visitor`, rejecting commas/duplicates).

So we do **not** have to invent the viewer from scratch. The right architecture is to give our 300-character swarm the same read-model contract as Kazusa's `/kazusa/events` + `observe` routes, then host a viewer frontend against it.

### 3.3 Proposed website architecture

```
                         ┌──────────────────────────────────────────┐
  OWNER (you) only        │ private host (127.0.0.1 / LAN / tunnel)   │
  ───────────────         │                                          │
  admin UI / token ──────▶│ Kazusa Gateway + plugin (public mode)    │
                          │   └─ /kazusa/events SSE (observe role)   │
                          │ adapter/router.py (slots, home lanes)    │
                          │ koboldcpp (--host 127.0.0.1,             │
                          │   --password, --adminpassword,           │
                          │   --cors-origin https://viewer.example)  │
                          └──────────────┬───────────────────────────┘
                                         │ one authenticated upstream SSE
                                         ▼
                          ┌──────────────────────────────────────────┐
  PUBLIC viewers          │ read-only relay (no keys, no POST writes) │
  ───────────────         │  • snapshot on connect + event fan-out    │
  browser ──HTTPS────────▶│  • GET /api/state, GET /api/events (SSE)  │
  (visitor)               │  • Last-Event-ID small ring replay        │
                          │  • backlog shedding, per-IP rate limit    │
                          └──────────────┬───────────────────────────┘
                                         ▼
                          static viewer UI (Next/Svelte/React)
                          map · 300-character roster · follow-a-character
                          observed chats · "right now" · timeline · queue status
```

**What "look around, not a passive Livestream" means concretely:**
1. **Map / places view:** who is where (`locations`, `places`, `whos-where`), filterable across 300 characters (virtualized list + search, don't render 300 DOM portraits at once).
2. **Follow a character:** click any character → their `AloneScene` (place, current task, latest thought) automatically promoted to `followedTalk` when they enter a huddle, plus their observed chat transcript — the exact behavior of `watch-view.tsx`.
3. **Timeline / journal scrub:** load recent `JOURNAL_RECENT_LIMIT` events on connect, page older history from `timeline`, with sim-time clock display (`clock` events) and pause/hold indicator.
4. **Live generation feel without raw token leakage:** if you want to show text appearing token-by-token, the relay can mirror token deltas from the adapter/router's *currently selected character turn* as a separate `delta` SSE event, scoped to a `genkey`/turn ID and **only for characters visible to visitors**; never stream the owner's played character or private prompts, and never expose `/api/extra/abort`, `/api/extra/generate/check`, or multiplayer endpoints.
5. **Read-only status:** show koboldcpp queue depth / active slot / tier via `/api/extra/perf` sampled by the private relay (never proxied raw), so viewers see why the world is waiting, without learning keys or endpoints.
6. **No write affordances:** the relay exposes no POST except (optionally) the owner's `POST /owner` sign-in; all `play`/`manage` routes stay on the private host. Even if a viewer hits the Kazusa gateway directly, `KAZUSA_AUTH_MODE=public` clamps to `visitor` → 403.

**Security checklist (from verified docs):**
- koboldcpp on `127.0.0.1` + `--password` + `--adminpassword`; fork's `--cors-origin` allowlist; don't load image/TTS models on a shared instance (unprotected endpoints).
- Never put `OPENCLAW_GATEWAY_TOKEN`, `KAZUSA_ADAPTER_TOKEN`, or provider keys in the relay/browser. Owner cookie is HMAC-signed timestamp only (upstream pattern).
- Public web origin is HTTPS (Cloudflare tunnel / reverse proxy); same-origin proxy for SSE so no CORS needed for the public frontend.
- Backpressure: drop slow SSE clients (`writableLength` cap) and reconnect with `Last-Event-ID` replay; cap seen-message set (upstream uses 1000) and journal window (200).
- Hide the owner's played character (`watchesOnly`), and sanitize journal monologues / tool args before publishing (no keys, path snippets, or private owner lines).
- Per-IP rate limit on the public relay; note that koboldcpp's own `--ratelimit` counts a tunnel as one IP, so rate-limit at the relay.

### 3.4 What to build (phased, reusing existing code)

| Phase | Deliverable | Grounded in |
|---|---|---|
| V0 | `npm run public` on pinned upstream Kazusa behind a tunnel; verify `visitor` 403 matrix + `watch-view` + owner cookie | `scripts/dev.mjs`, `access.test.ts`, `owner-session.ts` |
| V1 | Extract a minimal **read-model relay** (`GET /api/state`, `GET /api/events` SSE) with `observe`-only routes, snapshot-then-subscribe, backlog shedding, `Last-Event-ID` replay | `messaging/http.ts`, `realtime.ts`, `realtime-provider.tsx` |
| V2 | Standalone viewer UI (map, virtualized 300-char roster, follow-a-character, observed chats, timeline, queue status), no write buttons | `watch-view.tsx`, `whos-where.tsx`, `brain-activity.tsx` |
| V3 | Wire our swarm (`adapter/router.py` slots + home lanes + `complete_many`) to publish the same event contract; add optional turn-delta stream | `adapter/router.py` (P1/P3), `WORKLIST.md` parallelism plan |
| V4 | 300-character load test with deterministic background majority; measure cache-hit %, queue depth, and viewer fan-out before raising `maxConcurrentBrains` | `KAZUSA_PLAN.md`, `RUNBOOK.md` §4 |

---

## 4. Open questions / unverified claims to resolve before coding

1. Which GGUF model and GPU will the koboldcpp lane run, and does its tool-call format work with `--jinjatools`? (Determines whether `--parallelrequests` batching is usable at all.)
2. Do we run Kazusa's own Gateway/plugin as the authoritative world (recommended for V0–V2), or our Python/Dionysus overlay as the authority with a Kazusa-shaped event publisher? Mixing both = two worlds, avoid.
3. Are monologues/private thoughts of all 300 characters OK to show to anonymous viewers, or only the followed character's current thought? Kazusa already has a public/visitor policy; decide our redaction list explicitly.
4. Should owner sign-in be `KAZUSA_OWNER_SIGN_IN=1` (cookie) or `trusted-proxy` (reverse-proxy header)? Pick one; never both on the same public origin.
5. Does the user want to restore the trashed `koboldcpp-recovery-2026-12-27` fork/split kit? It is a recovery bundle for PR #8 (152 additive files), not a live-viewer feature, so it was left untouched.

---

## 5. Duplicate-feature audit (review of PR #31 + previous sessions)

Request: before implementing the new feature, check our own work and previous session work so we don't rebuild something that already exists.

### 5.1 What PR #31 actually added (commits `76f7c87`, `9bf8329`, `4c0fc52`)

| Area | PR #31 delivered | Already exists elsewhere? |
|---|---|---|
| `adapter/llm.py`, `adapter/router.py`, `adapter/server.py` | HTTP-date `Retry-After`, per-provider fallback model, empty-200 fallback, budget validation + locking, 413/400/401, `thinking` passthrough, pacing lanes (`conc`/rpm/rpd/tpd/weekly), `complete_many`, `state_path` | **Conceptually duplicates** Odysseus `src/key_pool.py` + `src/hermes_pacer.py` + LiteLLM Router (`docs/KEY_POOL.md`, `docs/HERMES_HARNESS.md`), and the Drive `KAZUSA_PLAN.md` home-lane design. But this is the *Dionysus-side standalone stdlib adapter* — no other code imports it, so these were real bugs/gaps in **this** codebase, not wasted work. |
| `overlay/src/attention/policy.ts` | `DEFER` (idle+routine 30s, busy+urgent 5s, urgent keywords) | **Duplicates concept** of upstream `AttentionAction` (`STEER|QUEUE_NEXT|DEFER|IGNORE`, `apps/kazusa/plugins/kazusa/src/decisions/*`, `perception/*`). Prototype-only mirror inside our standalone overlay. |
| `overlay/src/world/validation.ts` | HMAC signer, sorted-key canonical, hash-chained audit, duplicate-id rejection | **Duplicates concept** of upstream `ledger.ts` / `realtime.ts` journal seq + access policy; standalone prototype version. |
| `overlay/src/provider/{adapter,router}.ts` | 60s timeout, 503/`Retry-After`, required `fetchImpl`, failover | **Duplicates concept** of upstream `providers/*`, `models/*` routing; standalone prototype version. |
| `overlay/src/context/budget.ts`, `clock/dilation.ts`, `story-overlay/*`, P2 tests/CI/docs, P3 bootstrap/RUNBOOK/pool refresh/estimator | System prompt in `assembleContext`, speed validation, emoji normalization, empty-lines guard, cast-strip cycling, CI, docs, unified `ceil(len/4)` + tools/multimodal | Standalone overlay/DX work; **no duplicate subsystem** in the same runtime. Upstream has its own context engine (`context-engine/`) and clock (`clock/clock.ts`), but they are separate codebases. |

**Conclusion on PR #31:** it did not add a *new* product feature that the owner already had elsewhere; it fixed correctness and built a self-contained prototype adapter/overlay that does not collide with Odysseus or upstream Kazusa. However, several modules are deliberate **simplified mirrors of upstream Kazusa concepts** — worth flagging so they are never mistaken for the authoritative implementation.

### 5.2 Previous session work in this repo that would be duplicated

- `workbench/projects/litellm-gateway/` — Oracle A1 LiteLLM + Redis + Postgres gateway design, virtual keys, budgets, constraint linter. Odysseus `GATEWAY_HANDOFF.md` explicitly tracks it as Track F and forbids merging it with the embedded Hermes Lite router (F5). **Do not add another gateway/key-pool subsystem.**
- `workbench/projects/kobold-cli/` — Colab-hosted, password-protected KoboldCpp OpenAI-style API endpoint (`COLAB_LINK.txt`, `kobold-cli.ipynb`), intended as a pooled API for the AI team, not a viewer. **Do not add another koboldcpp hosting/link mechanism.**
- `google_drive/router.mjs` (downloaded GDrive slot-pool router, 577 lines) — tiered least-used-slot pool with `slots.json`/`usage.json`, `POOL_HOLD_MS`, first-byte timeout. If any slot-pool router is adopted, adapt **this** or Odysseus's `key_pool.py`, not a third implementation.

### 5.3 What the owner already has in `freeforall1932-design/odysseus-fork-but-api-dev`

| Capability | Existing implementation | Status |
|---|---|---|
| Multi-key rotation per provider | `src/key_pool.py`, `routes/provider_routes.py`, `docs/KEY_POOL.md`, `tests/test_key_pool.py` — priority + least-recently-used, 429/402/401 cooldowns, seamless mid-answer continuation, Fernet-encrypted `provider_keys` | **Shipped** |
| Paced multi-API harness ("Hermes Lite") | `src/hermes_{pacer,models,router,pii,harness,tools}.py` + `hermes-lite-harness/` standalone twin; per-key monotonic min-interval pacer, NVIDIA 38 RPM / OpenRouter `:free` 18 RPM, tiers A/B/C, `autofill_from_env()`, PII scrub, `litellm>=1.100.4` pin | **Shipped** |
| Free-tier lane evidence rules | `docs/FREE_TIER_LLM_POOL.md` — probe protocol (`/v1/models` + cheap request + observed `x-ratelimit-*`), conservative Groq 10/100 guard, native quota units, same-band failover | **Shipped as policy**; `scripts/free_lane_probe.py` not built |
| Agent-team swarm | `src/agent_team.py` — architect/implementer/reviewer sequential + parallel-safe roles, shared brief, RAG memory, `POST /api/team/run` | **Shipped** (task swarm, not 300-character world swarm) |
| Event-driven 300-character world loop | `docs/FREE_TIER_LLM_POOL.md` rule 5 explicitly says Odysseus has cron-style `task_scheduler.py`, **not** a `next_wake` world loop; "remains a future consumer-side design" | **Not implemented** |
| Oracle gateway for 400-entity NPC sim | `GATEWAY_HANDOFF.md` Track F: "documented, not built"; async worker queue in front of NPC sim not built; Kazusa consumer wiring pending owner decision | **Not built** |

### 5.4 Is the new feature genuinely new?

1. **"Hermes-style simpler auto rotation"** — **NOT new as a subsystem.** Already shipped in Odysseus (`key_pool.py` + `hermes_pacer.py` + standalone `hermes-lite-harness`), designed in `litellm-gateway/`, and partially present in our own `adapter/router.py` (P1 pacing lanes). At most, adding numbered env-key expansion + 429 cooldown rotation to our existing `Router` is a *small targeted delta* (~50–100 lines), not a feature project.
2. **"Live viewer website / shareable link"** — **NOT new either.** Upstream Kazusa already ships the exact visitor-only live view (`KAZUSA_AUTH_MODE=public`, `visitor: ["observe"]`, `/kazusa/events` SSE, `watch-view.tsx`, `owner-session.ts` HMAC cookie, `npm run public`). My earlier V1/V2 "read-model relay + standalone viewer UI" proposal would **duplicate upstream Kazusa** if the authoritative world is Kazusa's Gateway.
3. **Genuinely new and unimplemented anywhere:** (a) an event-driven `next_wake` / attention-gated **300-character world swarm** connected to one of the existing key pools and (b) the **cross-system wiring** (owner's koboldcpp/Odysseus pool → Kazusa world → read-only public link) with measured probe-backed lane limits. Both are integration, not new core engines.

---

## 6. Feasibility check — is it necessary to add it?

| Candidate | Necessary now? | Reason / cheaper alternative |
|---|---|---|
| New Hermes-lite rotation subsystem in `dionysus` | **No** | Already exists in **three** places: Odysseus `key_pool.py` + `hermes-lite-harness`, Dionysus `litellm-gateway` declarative `rotation_plan.json` + `build_rotation.py` (`docs/ROTATION.md`), and Drive `router.mjs`; plus our P1 `adapter/router.py` pacing lanes. Don't build a fourth. |
| Custom read-only relay + standalone viewer UI | **No** (if Kazusa Gateway is authoritative) | `npm run public` + Cloudflare tunnel already gives a visitor-only shareable link with owner sign-in. Build a relay only if our *separate* Python-swarm world is authoritative (would mean two worlds — avoid). |
| 300-character `next_wake` swarm scheduler | **Not yet** | Blocked on prerequisites: owner-machine Node 24 + exact `npm ci` for upstream, real keys + free-lane probes, koboldcpp GPU model/tool-call check, and a live world to measure. Research in `WORKLIST.md` recommends starting with a **small active cast + deterministic background NPCs**, not 300 LLM brains. |
| Free-lane bootstrap probe (`scripts/free_lane_probe.py`) | **Yes, cheap and high value** | Odysseus `FREE_TIER_LLM_POOL.md` rule 1 and Kazusa `RUNBOOK.md` both require probes before trusting any `unverified=True` lane; no live call has ever been made in this sandbox. |

**Overall verdict:** the new feature is **mostly already implemented across the owner's repos**. The responsible next step is *not* to code a rotation engine or a viewer website. It is (1) answer the shareable-link question with the existing `npm run public` + tunnel URL, (2) run the cheap lane probe on the owner machine, and (3) only after a live world exists, decide whether a 300-character `next_wake` scheduler is warranted.

---

## 7. Clarification: the link you can share for koboldcpp live viewing

Correcting my earlier framing: the ask was specifically **"what link can I share to people to live view"**, not koboldcpp multiplayer/saves/security internals. The direct answer from the crawled docs:

- **Koboldcpp has no read-only share link.** `http://localhost:5001` (or the `trycloudflare.com` URL printed by `Remote-Link.cmd`, or the Colab tunnel URL in `workbench/projects/kobold-cli/`) opens **KoboldAI Lite** — a full chat/editing UI. With `--multiplayer`, "Join Multiplayer" shares a *writable* story. None of those is viewer-only.
- **The shareable live-view link is Kazusa's public frontend**, not koboldcpp's. From `scripts/dev.mjs` (lines 11–20, 626, 646) and `apps/web/lib/auth/owner-session.ts`:
  ```sh
  # in workbench/projects/kazusa/upstream
  npm run public                                     # KAZUSA_AUTH_MODE=public, KAZUSA_OWNER_SIGN_IN=1, serves :3000
  cloudflared tunnel --url http://localhost:3000     # prints https://<id>.trycloudflare.com
  ```
  Share **`https://<id>.trycloudflare.com`** (or your own domain via tunnel). Everyone who opens it is `visitor` = `observe` only — they can look around the map, follow characters, see who is where, current tasks, thoughts, observed chats, and the timeline, but cannot send messages, move characters, pause the clock, or change models/keys. You (owner) sign in from that same URL with `OPENCLAW_GATEWAY_TOKEN` to get an HMAC-signed cookie; the Gateway stays on `127.0.0.1:18789` and koboldcpp stays on `127.0.0.1:5001`, so neither is ever exposed by the shared link.
- In Docker/`--container` mode (`Dockerfile` `EXPOSE 3000`), put a TLS reverse proxy/tunnel in front of port 3000 with the same `KAZUSA_AUTH_MODE=public` + `KAZUSA_OWNER_SIGN_IN=1` settings.
- Useful facts retained for Kazusa from the koboldcpp crawl (kept out of the viewer link): koboldcpp is one private inference lane behind the adapter, serial by default (`--multiuser 10` = 1 running + 9 waiting), `--parallelrequests N` batching drops to serial for tool calls, and `/api/extra/perf` is the queue-depth signal for the swarm.

> **Task board:** see `workbench/research/post-p3-findings-and-tasks-2027-01-01.md` for the withdrawn asks, prioritized A–D task list, and evidence index.
