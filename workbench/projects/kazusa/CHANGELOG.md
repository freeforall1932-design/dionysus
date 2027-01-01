# Kazusa workbench — changelog

Audit trail of work done on this branch (`arena/1aa7b518-dionysus`), for
future-session review. Newest first.

## 2026-12-31 — Router pool expansion + Cloudflare re-add + fork found

**Commit `bf0df76`** verified the DeepSeek pool. This session expands the
small tier and re-adds Cloudflare per the user's clarification.

- **Cloudflare re-added** to the big tier (DeepSeek) and small tier (Qwen
  27B): the user hadn't tried it, not excluded it, and the Dec 31 catalog
  confirms it is current/refillable (10k neurons/day, 300 RPM).
- **Small tier expanded from 1 Gemma 4 31B provider to 9 providers**: 5 serve
  Gemma 4 31B directly (Google AI Studio, Heli, AIHubMix, Requesty, AMD
  Radeon Cloud) plus 4 equal-27B alternatives (Groq, ModelScope, Cloudflare,
  SEA-LION). Mined from the two repos' 103-provider catalog for models
  equal/higher than Gemma 4 31B. No longer a single point of failure.
- **Big tier** now 7 DeepSeek hosts (added Cloudflare alongside ModelScope,
  Token Harbor, Zro, CheapLLM, MegaSeek).
- **Fork of `alistaitsacle/free-llm-api-keys`**: the original is blocked by
  GitHub (TOS). The live same-named successor is
  **`freellms/free-llm-api-keys`** (113 stars, 13 forks, pushed 2026-12-22,
  23 providers, no card). Recorded in the router README.

41 tests pass.

## 2026-12-31 — Router model-fit fix + verified DeepSeek provider pool

**Commit `86df06f`** fixed the character-fit axis (size small/big, not
flash/reasoning). **This session** corrected the provider pool against
`maybe.md` (Drive) + fresh Dec 2026 checks.

### Provider pool correction (verified, not guessed)
Re-checked the off-site "free DeepSeek API key, no card, refillable" claims:
- **Chutes.ai — discontinued** (free tier retired 2026-03-15, per `maybe.md`).
  Removed.
- **NVIDIA NIM** — 1,000 credits are one-time, not refillable. Removed.
- **AxForge** — now requires a card check (not no-card). Removed.
- **Cloudflare Workers AI** — excluded per the user's direction (though it is
  genuinely current/refillable).
- **Venice.ai** — web-UI only; API Playground = 0 free credits/day. Not a key.

**Big-tier (DeepSeek) pool now uses only verified free, no-card, refillable
hosts:** ModelScope (2,000 RPD), Token Harbor (60 RPM/1800 RPH, rolling
7-day), Zro/MoonMath (daily), CheapLLM (hourly token refill), MegaSeek
(100M tokens/day). Small-tier unchanged (Google AI Studio, Heli, Groq for
Gemma 4 31B / small alternatives).

41 tests still pass. See `adapter/router/README.md` for the full verified table.

## 2026-12-31 — Character-embodiment baseline + story-board re-scope

**Commits:** `cbc0c7a` (peek-gated storyboard re-scope), and this session's
embodiment/docs work (uncommitted at time of writing — commit before the turn
ends).

### Story-overlay re-scope (commit `cbc0c7a`)
- Replaced the figure-on-stage / scene-store bridge with a **minimal
  peek-gated chat→file-calls storyboard**. The user *is* the viewer — no
  observer figure, no walking machinery.
- `file-calls.ts`: core `FileCall` model (`expression`, `accessory`, `move`,
  `interact`, `sfx`), emoji→expression/accessory map, `toFileCalls` converter,
  and the peek gate `fileCallsFor(line, looking)` — **no file calls when
  nobody is looking** (client/user-side); when peeking, the chat converts to
  actual file calls (PNGs moving/closing distance, smack, smash SFX).
- `PeekBoard.tsx`: peek on/off gate; plain chat when not peeking, the converted
  file-call timeline when peeking. No `SceneView`/`applySceneEvent`.
- Removed `scene-bridge.ts`, `ReactionBoard.tsx`, `emoji-board.*`.
- 48 offline tests pass (`node --experimental-strip-types file-calls.test.ts`).

### Character-embodiment baseline (this session)
- Researched character-embodiment benchmarks (CharacterEval, RoleLLM/RoleBench,
  InCharacter, RoleEval, RPEval, RMTBench, RoleMRC, CharacterBox, PCL,
  RoleRAG). Findings: `story-overlay/embodiment/CHARACTER_EMBODIMENT_RESEARCH.md`.
- Inspected kazusa's embodiment plumbing: the **character card**
  (`entities/characters/<id>.md`, replaces `IDENTITY.md`/`SOUL.md` = the soul),
  the **roleplay-conventions skill** (`apps/kazusa/shared/skills/roleplay-conventions/SKILL.md`
  = the baseline brain instructions), the context-engine system-prompt assembly,
  and the turn-end **voice reminder** (own-eyes layer).
- Found the baseline **lacks**: explicit identity-lock/"brain-and-soul" framing,
  Persona-Behavior/Persona-Utterance guidance, knowledge boundaries, anti-drift
  re-centering, and a story-board output contract.
- Added `story-overlay/embodiment/baseline-instructions.md`: an **addition** to
  the roleplay skill (not a replacement) that adds the missing embodiment
  instructions, synced to kazusa's existing baseline, with a **`ChatLine`
  output contract** that maps the character's actions to the story-board
  file-call format so embodiment does **not break** the peek board.

### Docs / process (this session)
- `WORKLIST.md` — what's not done yet.
- `SESSION_HANDOFF.md` — what was done last session, for the next one.

## 2026-12-31 — God-peeker rename (commit `e165174`)
- Replaced the "ghost viewer walking up" observer with "a god that peeks in at
  the character's chat" (`GHOST_VIEWER` → `GOD_PEEKER`). Later superseded by the
  peek-gate re-scope above (no observer figure at all).

## 2026-12-31 — Story-mode overlay prototype (commit `288e595`)
- First cut of the theatrical story-mode overlay (scripted `StoryController` +
  `scene-bridge` + `StoryStage`). Reused kazusa's `SceneFigure`/`SceneView`.
  Later superseded by the peek-gated re-scope.

## 2026-12-30 — Kazusa provider adapter (commit `4e3d372`)
- Stdlib-only OpenAI-compatible provider adapter (`adapter/`): local-first with
  cloud fallback, timeouts + token budgets, Retry-After-aware retries, sticky
  per-session routing, non-streaming idempotent retries. 19 offline tests.
- Verified kazusa runtime (2861 passed under registry substitute).

## 2026-12-30 — Gateway CI + linter hardening (commit `c4c49f0`)
- `.github/workflows/litellm-gateway.yml`; linter hardening (safe-floor
  `1.101.0`, `env-ref-undefined`, `rotation-mount-mismatch`, `_as_int` crash
  fix, rotation mount fix); Odysseus pin-floor doc updates. 127 tests.

## Google Drive files fetched (2026-12-31)
- `KAZUSA_PLAN.md` (master character-pool plan), `SWARM_PLAN.md` (v2,
  superseded), `router.mjs` (the runnable "today" slot-pool router, saved to
  `google_drive/router.mjs`, gitignored). Complements the Python adapter.
