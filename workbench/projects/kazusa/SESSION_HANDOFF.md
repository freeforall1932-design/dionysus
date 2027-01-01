# Kazusa — session handoff

For the next session. Read this first. Branch: **`arena/1aa7b518-dionysus`**
(status `pr_open`, PR #30 open against `dionysus`).

## Where things stand (end of 2026-12-31)

All work is committed + pushed on `arena/1aa7b518-dionysus`. PR #30 has 4
commits: `c4c49f0` (gateway CI), `4e3d372` (kazusa provider adapter),
`288e595` (first story-overlay cut), `e165174` (god-peeker rename),
`cbc0c7a` (peek-gated storyboard re-scope). **Always commit before a turn ends**
— the sandbox resets to a fresh clone and only pushed work survives.

## What this session did

1. **Answered the wayang question.** The moving-PNG rendering layer is
   **already implemented** in kazusa (`SceneFigure`/`SceneView`/`DialogueBox`/
   `Backdrop`/`DomRenderer` — Blue Archive-style visual story). The overlay we
   build is the **director** on top.
2. **Built a minimal peek-gated storyboard** (`workbench/projects/kazusa/story-overlay/`).
   The user *is* the viewer. Model:
   - **Nobody looking → plain chat**, no file calls (client/user-side gate).
   - **User peeking → the chat converts to actual file calls**: `expression`,
     `accessory` (from an emoji), `move`, `interact`, `sfx` (from an action).
   - No observer figure, no walking machinery, no `SceneView`/`applySceneEvent`.
   - Core: `file-calls.ts` (pure, 48 tests pass via
     `node --experimental-strip-types`). Component: `PeekBoard.tsx`.
3. **Researched character-embodiment benchmarks** and wrote
   `story-overlay/embodiment/CHARACTER_EMBODIMENT_RESEARCH.md`. Key
   benchmarks: CharacterEval (PB/PU), RoleLLM/RoleBench, InCharacter, RoleEval,
   RPEval, RMTBench, RoleMRC, CharacterBox. Character embodiment is a
   benchmarked subfield of LLM role-playing; no single "characteristic model" —
   it's a capability measured by these benchmarks, driven by card + baseline
   instructions.
4. **Inspected kazusa's embodiment plumbing**: the **character card**
   (`entities/characters/<id>.md`, replaces `IDENTITY.md`/`SOUL.md` = the
   soul), the **roleplay-conventions skill** (baseline brain instructions),
   the context-engine system-prompt assembly, the turn-end **voice reminder**
   (own-eyes layer).
5. **Added `story-overlay/embodiment/baseline-instructions.md`**: an *addition*
   to the roleplay skill (not a replacement) adding the missing embodiment
   instructions — identity-lock/"brain-and-soul", Persona-Behavior/Utterance,
   knowledge boundaries, anti-drift re-centering — with a **`ChatLine` output
   contract** that maps the character's actions to the story-board file-call
   format so it **does not break** the peek board.
6. **Wrote process docs**: `CHANGELOG.md`, `WORKLIST.md`, this handoff.

## Key facts to remember

- **Kazusa scene components are store-driven**, not prop-driven:
  `SceneFigure`/`DialogueBox`/`Backdrop` read from the scene store via
  `applySceneEvent`/hooks. The live director feeds `SceneEvent`s into
  `applySceneEvent(chatId, event)`. (We dropped this path in the peek-board
  re-scope per the user's "no figure on stage" direction.)
- **Kazusa character card** = `entities/characters/<id>.md`; replaces
  `IDENTITY.md`/`SOUL.md`; has knowledge layers (`knownBy`) and an own-eyes
  voice layer read at turn end.
- **`ChatLine` shape** (the story-board contract): `{ speakerId, text, emoji?,
  action? }` where `action = { move?, target?, interact?, sfx? }`. Emoji map in
  `file-calls.ts` (`EMOJI_EXPRESSIONS`).
- **Node 22** runs the TS tests via `node --experimental-strip-types` (no test
  framework). Parameter properties are NOT supported in strip-only mode — use
  explicit fields.
- **`google_drive/` is gitignored**; the fetched `router.mjs` is a reference,
  not repo content.
- **Sandbox resets** lose uncommitted/unpushed work. Commit + push every turn.

## Immediate next steps (pick from WORKLIST.md)

- Highest-value next: **apply `baseline-instructions.md`** to a real kazusa
  world (as `authoredGuidance` or a vendored skill — do NOT edit the submodule
  blindly), and **build the file-call renderer** that consumes
  `expression/accessory/move/interact/sfx`.
- Then wire `PeekBoard` to a live chat stream + the adapter generating
  `ChatLine`-shaped output.

## File map

- `workbench/projects/kazusa/story-overlay/` — peek board: `file-calls.ts`,
  `PeekBoard.tsx`, `mock-cast.ts`, `file-calls.test.ts`, `README.md`.
- `workbench/projects/kazusa/story-overlay/embodiment/` — `baseline-instructions.md`,
  `CHARACTER_EMBODIMENT_RESEARCH.md`.
- `workbench/projects/kazusa/adapter/` — provider adapter (Item 1, done).
- `workbench/projects/kazusa/CHANGELOG.md`, `WORKLIST.md`, `SESSION_HANDOFF.md`.
- `google_drive/router.mjs` — fetched reference (gitignored).
