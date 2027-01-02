# Kazusa workbench — worklist

Status as of 2027-01-01 (P0–P2 complete; P3 in progress). Executable tracking
list. **Authoritative plan:** Google Drive `KAZUSA_PLAN.md` (Dec 31, 2026) —
see `README.md` → *Authoritative plan*. In-repo `FACILITATION_PLAN.md` and
Drive `SWARM_PLAN.md` are archived historical drafts.
Prioritized review 2027-01-01 (repo audit + GDrive `Kazusa` folder, incl.
2027-01-01 00:56 provider exports, `maybe.md`, `KAZUSA_PLAN.md`,
`SWARM_PLAN.md`, `router.mjs`). Highest-value first.

## P0 — bugs that break correctness / lose data / leak quota (fix before parallelism)

> **Done 2027-01-01:** all six P0 items implemented + tested. Python 53 tests
> (was 42, +11 in `adapter/tests/test_p0_fixes.py`), TS 35 tests (was 33, +2
> in `overlay/test/context.test.ts`), `tsc --noEmit` clean, story-overlay 48
> still green.

- [x] **Fix `Retry-After` HTTP-date clock bug (provider benched forever).**
  `adapter/llm.py:216-232` + `adapter/router.py:388-404` — `_retry_after()`
  subtracts `time.monotonic` from an epoch timestamp, returning ~1.7B seconds
  for a date 60s out. In `llm.py` the sleep is capped at 30s (always sleeps
  30s); in `router.py:372` `_cool[name] = clock + wait` is uncapped, so one
  date header benches the lane ~forever. Tests only use `Retry-After: 0`.
  Fix: use `time.time()` for date math; add a date-header test.
- [x] **Fix `default_pool()` unreachable hosts + unusable Cloudflare URLs.**
  `adapter/router.py:444-558` — `requesty` (`google/gemma-4-31b-it`) and
  `amd-radeon` (`Gemma-4-31B-IT`) are in `providers` but not in `models`, so
  `compatible_fallbacks()` excludes them (chain is 7 hosts, not the claimed
  9). Both Cloudflare entries contain literal `{account_id}` with no
  substitution. Fix: add the 2 missing `ModelSpec`s; require/substitute
  `account_id` or drop the entries; add a test that every provider model is
  in the catalog.
- [x] **Fix `assembleContext()` dropping the system prompt.**
  `overlay/src/context/budget.ts:38-50` — returns `messages: kept` without
  the system prompt, though `totalTokens` includes it. Also a single newest
  message larger than budget is kept anyway, violating the cap with
  `infeasible:false`. Tests never assert system presence. Fix: prepend
  system, flag oversize-newest as infeasible, add tests.
- [x] **Harden `server.py` (auth, size cap, input validation).**
  `adapter/server.py:29-56` — no auth (dangerous with `--host 0.0.0.0`
  since it forwards with the cloud key), `int(Content-Length)` raises
  uncaught `ValueError` on garbage, `rfile.read(length)` unbounded (DoS),
  `messages` not type-checked (string → `AttributeError`, dropped
  connection not 400). Fix: optional bearer token, 1–5 MB cap, validate
  `messages` is a list of dicts, return 400.
- [x] **Fix `llm.py` fallback model + empty-200 success.**
  `adapter/llm.py:131-145,176-190` — `body["model"]` fixed before the loop,
  so fallback sends the local model name to the cloud endpoint. `router.py`
  already does per-provider model correctly. `_safe_json` returns `{}` on
  non-JSON and `complete()` returns it as success (verified: empty 200 →
  `{}`). Fix: per-provider model, validate `choices` present.
- [x] **Add thread safety for shared state.**
  `adapter/llm.py:108` (`_sticky_cloud`), `adapter/router.py:257` (`_cool`),
  `overlay/src/clock/dilation.ts`, `src/world/validation.ts`,
  `src/npc/scheduler.ts` — all mutated without locks while `server.py`
  uses `ThreadingHTTPServer`. Under concurrent characters this races.
  Fix: `threading.Lock` (Python) / single-queue funnel (TS).

## P1 — risky code that blocks multi-provider parallelism

- [x] **Per-provider rate pacing + cross-character job queue (core gap).**
  `adapter/router.py` records `rpm/rpd/tpm/tpd` but only uses them for
  ordering; enforcement is cool-after-429 only. No token bucket, no
  semaphore, no daily/weekly budget enforcement. A 300-character burst
  429s every lane at once. See “Multi-threading parallelism plan” below.
- [x] **Fix TS `StickyRouter` silent mocks + no failover.**
  `overlay/src/provider/router.ts:24-38` — without `fetchImpl` it builds
  `MockProvider`s (echo text) instead of erroring. Production misconfig
  returns fake output as model output. Fix: require `fetchImpl`, implement
  tiered failover or rename.
- [x] **Fix TS adapter: no timeout, 503 never retried, `Retry-After` date → `NaN`.**
  `overlay/src/provider/adapter.ts:118-142` — `fetch` has no `AbortSignal`,
  only 429 is retryable (Python retries 429+503), `parseInt(date)*1000` →
  `NaN` and `withRetryAfter` sleeps `NaN`. Fix: timeout, retry 503, parse
  date.
- [x] **Fix `WorldValidator` signature theater + audit chain.**
  `overlay/src/world/validation.ts:40-72` — no signer → any string passes
  for sensitive tools; `canonical()` uses insertion-order `JSON.stringify`;
  `auditLine()` hashes independently (deletion/reorder undetectable);
  duplicate `p.id` silently overwrites `pending`. Fix: sorted-keys
  canonical, HMAC, hash-chain, reject duplicate ids.
- [x] **Fix `derive_thinking()` substring false positives + dead code.**
  `adapter/router.py:168-196` — `_SMALL_HINTS` never used; `_BIG_HINTS`
  matches substrings (`"deepseek fan"` → big, verified); `size` override
  unvalidated. Fix: word-boundary matching or explicit tier field.
- [x] **Fix `AttentionPolicy` never emitting `DEFER`.**
  `overlay/src/attention/policy.ts:22-38` — queues *any* non-direct message
  when idle; `DEFER` dead. Fix: urgency/name-mention check or document.
- [x] **Handle DeepSeek thinking/tool-call bug (Drive `KAZUSA_PLAN.md §8`).**
  No `thinking: disabled`, no reasoning store/replay, no two-step
  (tool → result) test. DeepSeek with tools rejects turn 2. Fix: add flag +
  two-step test before adding DeepSeek lanes.
- [x] **Keys in plain text with no repo guidance.**
  Drive `router.mjs` stores keys in `pool-data/slots.json` (0600, plain
  text). Repo has no `.env.example`, no `pool-data/` gitignore, no
  secret-handling docs. Fix: add all three.
> **Done 2027-01-01:** all eight P1 items implemented + tested. Python 61
> tests (was 53, +8 in `adapter/tests/test_p0_fixes.py`); TS overlay 45
> tests (was 35, +10 across `attention`/`world`/`provider`); story-overlay
> 48 still green; `tsc --noEmit` clean.
>
> - **Pacing + queue:** `Router` now enforces per-provider token bucket
>   (rpm), per-lane concurrency (`conc`, 2–4 per pool provider), daily
>   (rpd/tpd) and weekly (`weekly_tokens`) budgets, and a global in-flight
>   cap; `complete()` waits for the soonest lane up to `max_wait` then
>   raises `RateLimited`. `complete_many(jobs, max_workers=8)` runs
>   cross-character jobs concurrently, preserving order and isolating
>   per-job failures. Daily/weekly counters optionally persist to
>   `state_path` JSON so restarts don't reset weekly budgets.
> - **TS `StickyRouter`:** `fetchImpl` is now required (throws without it);
>   new `chat()` fails over on 429/5xx, never on
>   `NonReplayableCompletionError`.
> - **TS adapter:** 60s `AbortController` timeout (408 on abort), 503
>   retryable like 429, `parseRetryAfterMs()` handles seconds + HTTP-date
>   (never `NaN`).
> - **`WorldValidator`:** HMAC-SHA256 signer, sorted-keys `stableStringify`
>   canonical form, hash-chained audit log (GENESIS-seeded), duplicate-id
>   rejection, unknown-commit now audited.
> - **`derive_thinking`:** word-boundary hint matching (`"deepseek fan"` →
>   small), `_SMALL_HINTS` consulted, `size` override validated.
> - **`AttentionPolicy`:** `DEFER` now emitted — idle+routine defers 30s,
>   busy+urgent defers 5s; urgent keywords queue when idle.
> - **DeepSeek:** `thinking` param on `Router.complete()` /
>   `ProviderAdapter.complete()` / server passthrough; send
>   `thinking: "disabled"` until reasoning replay exists.
> - **Secrets:** `adapter/.env.example`, `adapter/.gitignore` + overlay
>   `pool-data/`/`pool_state.json` ignores, env-only key guidance.

## P2 — missing tests

- [x] **Add tests for untested paths:** HTTP-date `Retry-After`; empty/invalid
  200 body; fallback model name; server bad `Content-Length` / non-list
  `messages`; Cloudflare placeholder; requesty/amd reachability;
  `assembleContext` system presence + oversize-newest; `ClockDilation`
  negative `initialSpeed`; `WorldValidator` key-order/duplicate-id;
  `PeekBoard` empty `lines`; emoji VS16/skin-tone; TS 503/`NaN`/timeout;
  `StickyRouter` mock fallback; concurrent access.
- [x] **Fix test-count docs:** `adapter/README.md` says 40,
  `adapter/router/README.md` says 41, `overlay/README.md` says 33 and 28.
  Actual 2027-01-01: 42 Python + 48 story-overlay (verified). One source of
  truth or drop counts.
- [x] **Add CI for Kazusa:** `.github/workflows/` has 8 workflows, none
  touch `workbench/projects/kazusa/`. Add `kazusa.yml` running adapter
  unittest, overlay `vitest`/`tsc`, story-overlay `strip-types`.
- [x] **Add contract tests:** OpenAI `choices/usage/tool_calls` shape +
  two-step tool loop via recorded fixtures (no network). `router.mjs`
  probe is single-step and gitignored.
> **Done 2027-01-01:** all four P2 items implemented + tested. Python 68
> tests (was 61, +7: 4 in `adapter/tests/test_p2_paths.py`, 3 in
> `adapter/tests/test_contract.py`); TS overlay 49 tests (was 45, +4 in
> `clock`/`provider`); story-overlay 58 tests (was 48, +10 in
> `file-calls.test.ts`); `tsc --noEmit` clean.
>
> - **Untested paths:** ClockDilation negative `initialSpeed` now validated
>   in the constructor (was bypassing `setSpeed`) + test; emoji VS16 /
>   skin-tone normalization in `expressionFor` + tests; `lineAt()` helper
>   fixes the `PeekBoard` empty-`lines` crash (`lines[-1]` → `undefined`)
>   + tests; TS adapter timeout → 408 test; Cloudflare `{account_id}`
>   placeholder pinned by test; `complete_many` per-lane `conc` and
>   concurrent `complete()` thread-safety tests. (HTTP-date Retry-After,
>   empty 200, fallback model, server validation, requesty/amd reachability,
>   `assembleContext`, `WorldValidator` key-order/duplicate-id, 503/`NaN`,
>   `StickyRouter` mock fallback were covered in P0/P1.)
> - **Test-count docs:** `adapter/README.md`, `adapter/router/README.md`,
>   `overlay/README.md` updated to verified counts (68 Python / 49 TS /
>   58 story-overlay) with recount commands.
> - **CI:** `.github/workflows/kazusa.yml` — three jobs (adapter unittest,
>   overlay `npm ci` + `tsc` + `vitest`, story-overlay strip-types), path-
>   filtered to `workbench/projects/kazusa/**`, pinned actions.
> - **Contract tests:** `adapter/tests/test_contract.py` — recorded-fixture
>   OpenAI shape (`choices`/`usage`/`tool_calls` passthrough, tools in
>   request body) + the DeepSeek two-step tool loop (turn 1 `tool_calls`,
>   turn 2 tool result → final answer, `thinking: "disabled"` on both
>   turns), no network.

## P3 — documentation / DX

- [x] **Bootstrap for empty `upstream/`:** fresh clone has `-158ef70…`
  (uninitialized). Add `scripts/bootstrap.sh` + `make check`.
- [x] **Declare one authoritative plan:** `FACILITATION_PLAN.md` (repo,
  Dec 29) vs Drive `KAZUSA_PLAN.md` (says it replaces `PLAN/PROVIDERS/SWARM`)
  vs Drive `SWARM_PLAN.md`. Mark Drive `KAZUSA_PLAN.md` authoritative,
  archive the rest.
- [x] **Refresh `default_pool()` from Drive Jan 1 research:** repo serves
  Heli/AIHubMix/Requesty/AMD/SEA-LION/CheapLLM/Zro/TokenHarbor; Drive best
  picks are Vaaya/Munito/Inferaft/dl.new/AetherComputee/MegaSeek/
  OrcaRouter/Openference/UnoRouter/SuperToken. MegaSeek “100M/day” flagged
  “test before relying”. Mark unverified hosts.
- [x] **Write missing `RUNBOOK.md` + `.env.example`:** promised in
  `FACILITATION_PLAN.md §5`, never written (Node 24, `npm ci`, keys,
  “Thinking at once” sizing).
- [x] **Story-overlay nits:** `PeekBoard.tsx:44` crashes on empty `lines`;
  `file-calls.ts:83-86` exact-matches emoji (misses VS16/skin-tone/embedded);
  cast-strip `findIndex` always jumps to first line. Fix: guards, normalize
  emoji, next-line cycling.
- [x] **Unify token estimators:** Python `len//4` (floor), TS `ceil(len/4)`,
  `router.mjs` `byteLength/4`; budget checks ignore `tools`/multimodal.
  Fix: single estimator including tools.
> **Done 2027-01-01:** all six P3 items implemented + tested. Python 94 tests
> (was 68, +6 in `adapter/tests/test_p3_paths.py`, +6 in
> `adapter/tests/test_free_lane_probe.py`, +7 in
> `adapter/tests/test_public_view_contract.py`, +7 in
> `adapter/tests/test_owner_gates.py`), TS overlay 50 tests (was
> 49, +1 in `context.test.ts`), story-overlay 68 tests (was 58, +10 in
> `file-calls.test.ts`), `tsc --noEmit` clean. `make -C
> workbench/projects/kazusa check` and `bash scripts/bootstrap.sh` both pass
> end-to-end (submodule verified at pinned `158ef704…`).
>
> - **Bootstrap:** `scripts/bootstrap.sh` (submodule init + pinned-HEAD check
>   + `npm ci` in overlay + `make check`) and `Makefile` (`make check`,
>   `make bootstrap`).
> - **Authoritative plan:** `README.md` and `WORKLIST.md` header declare Drive
>   `KAZUSA_PLAN.md` authoritative; `FACILITATION_PLAN.md` carries an ARCHIVED
>   banner; Drive `SWARM_PLAN.md` noted as superseded historical draft.
> - **Pool refresh:** `default_pool()` gains dl.new (weekly 10M), Vaaya,
>   OrcaRouter, Openference, UnoRouter (×2) with `reset` / `unverified` flags
>   on `ProviderSpec`; MegaSeek flagged unverified ("100M/day — test before
>   relying"). Munito/Inferaft/AetherComputee/SuperToken documented in
>   `RUNBOOK.md` as pending base-URL verification.
> - **RUNBOOK.md + .env.example:** owner-machine setup (Node 24, exact `npm ci`
>   sandbox gate, keys, Cloudflare `{account_id}`, "Thinking at once" = Σ lane
>   `conc` starting at 8, pool status, estimator convention, live smoke test).
> - **Story-overlay nits:** empty `lines` guard + embedded/VS16/skin-tone
>   emoji + cast-strip `nextLineFor()` cycling, all with offline tests.
> - **Unified token estimator:** Python `estimate_tokens` switched from floor
>   to `ceil(len/4)`; shared `estimate_request_tokens` (Python) and
>   `estimateMessagesTokens` (TS) include tools + multimodal content in both
>   adapter and router budget gates. External `router.mjs` noted for later
>   alignment when ported into the repo.

## Multi-threading parallelism plan (Drive `KAZUSA_PLAN.md` + `SWARM_PLAN.md` + `export_913…`/`export_118…`)

Current state (after P0/P1): the Python `Router` has pacing lanes
(token-bucket RPM, per-lane `conc`, daily/weekly caps, `complete_many` with a
thread pool), but no home-lane/detour assignment or disk-persisted counters
yet. The external Drive `router.mjs` is a tiered least-used-slot pool with no
home lanes/pools/caps. The planned home-lane design below is not built in the
repo.

1. **Fix P0 first** (date clock, pool reachability, per-provider model,
   DeepSeek `thinking: disabled` + two-step test). Parallelism amplifies
   these bugs.
2. **Lane = one provider account** with RPM/TPM/RPD/TPD/concurrency/
   cooldown/budget. Token bucket + semaphore per lane; persist daily/weekly
   counters to disk (SQLite WAL) so restart doesn't reset dl.new weekly.
   Start: 2 paid (MiMo Flash, DeepSeek Flash) + 3–4 free lanes. One key
   per provider, never multiple accounts per provider.
3. **Home lane + detour + pools:** spread characters ∝ capacity, sticky by
   session ID (`sendSessionAffinityHeaders` + `supportsPromptCacheKey`),
   switch only between turns, keep model family. `pool-deep` ~10% (MiMo
   Pro), `pool-light` rest. DeepSeek: don't split `user_id`. Log real
   cache % first (80% assumption drives $19–$140/mo math).
4. **Concurrency sizing:** Kazusa “Thinking at once” = Σ conc of tier 0/1
   lanes. Start at **8** (6,400 calls/day = 4.4/min, <1 in flight avg at
   10s). Raise only if queue builds. Global tick scheduler, skip unchanged
   characters. Don't batch 10 chars/call initially (conflicts with
   per-character voice/cache); batching is a later optimization with JSON
   validation + retry on different lane.
5. **Failure table (Drive §6):** 429+date → wait; 429 no date/5xx →
   jittered backoff, pause after 3; slow/hang → 60–90s timeout (DeepSeek
   can hold 10 min); stream break → fail turn, never replay; too-long →
   skip lane; 401/402 → bench + alert, never pass to Kazusa; model retired
   → daily refresh; no tool call → count/drop model; refusal → log, don't
   resend elsewhere; hard daily $ cap per lane; all busy → 429 +
   `Retry-After` (runtime waits).
6. **Provider picks (Jan 1 Drive data):** workhorses Vaaya (30 RPM), Munito
   (1M/day), Inferaft (thru Jan 8), MegaSeek (test first); buffers dl.new
   (weekly), AetherComputee (monthly+daily claim), OrcaRouter/Openference;
   emergency Baseten/Fireworks/OpenRouter Gemma (50/day); Gemma/Qwen via
   Google AI Studio direct + Groq Qwen. Keep private code off free tiers
   (retention policies).
7. **Observability before scale:** log cached tokens + cost/call + latency
   + error rate per lane; blind-audition 5 characters × each model; assign
   via card-rating script; lane web page last.

## Story-overlay / peek board

- [ ] **Wire `PeekBoard` to a live chat stream.** The component is pure over the
  file-call model and runs offline, but `lines` is mocked. Point it at kazusa's
  live chat (each incoming message with an emoji/action becomes a board beat).
- [ ] **Real renderer for file calls.** `file-calls.ts` produces calls; nothing
  consumes them yet. Build the consumer: `expression`/`accessory` → character
  PNG, `move`/`interact` → `SceneFigure` (or a sprite layer), `sfx` → sound
  playback. This is the downstream of the peek board.
- [ ] **Emoji/action generation.** Nothing generates emoji-bearing chat lines
  yet. The adapter (`workbench/projects/kazusa/adapter/`) is the LLM gateway; add a prompt/contract so
  the model emits `ChatLine`-shaped output (text + emoji + action) per the
  baseline-instructions output contract (§6).
- [ ] **Peek = opening the view.** The peek gate is a manual toggle in the
  prototype. Tie it to the user actually opening/focusing the scene view.

## Character embodiment

- [ ] **Apply `baseline-instructions.md` to kazusa.** The instructions are
  written as an addition to the `roleplay-conventions` skill, but they are not
  yet committed into the kazusa submodule (which is third-party — decide
  whether to fork/vendor the skill or ship it as an `authoredGuidance` page in
  a world). Do NOT edit the submodule blindly.
- [ ] **Extend the emoji map.** `EMOJI_EXPRESSIONS` has 8 entries; add more
  (the user mentioned ASCII-art emoji as an alternative caller). Keep the
  `ChatLine` contract unchanged.
- [ ] **Measure embodiment.** No eval yet. If desired, port a lightweight
  CharacterEval/InCharacter-style check (personality fidelity, in-character
  consistency, knowledge-boundary adherence) against the adapter + baseline.
- [ ] **Sync voice reminder.** The baseline instructions reference the turn-end
  voice reminder; confirm the own-eyes layer in the card is populated for
  characters that use the embodiment block.

## Adapter (provider)

- [ ] **Per-provider rate pacing + cross-character job queue.** The harness
  check found 3 gaps: no per-provider rate pacing, no cross-character job
  queue, single-process gate. The adapter handles retries/budgets but not
  cross-character queueing. (See P1 + parallelism plan above.)
- [ ] **Streaming.** The adapter is non-streaming by design (no partial tool-
  call replay). If streaming is needed later, revisit with idempotency care.

## Process / docs

- [x] **PR #30 review/merge.** Merged at `65c588a` (2027-01-01 HEAD). Closed.
- [ ] **Audit the embodiment additions** against the story-board format after
  a live run, to confirm no format breakage (the contract is written to avoid
  it, but it is unverified against a real model output).
