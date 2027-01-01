# Kazusa workbench — worklist (not done yet)

Status as of 2026-12-31. Items not yet complete, for future sessions to pick up.

## Story-overlay / peek board

- [ ] **Wire `PeekBoard` to a live chat stream.** The component is pure over the
  file-call model and runs offline, but `lines` is mocked. Point it at kazusa's
  live chat (each incoming message with an emoji/action becomes a board beat).
- [ ] **Real renderer for file calls.** `file-calls.ts` produces calls; nothing
  consumes them yet. Build the consumer: `expression`/`accessory` → character
  PNG, `move`/`interact` → `SceneFigure` (or a sprite layer), `sfx` → sound
  playback. This is the downstream of the peek board.
- [ ] **Emoji/action generation.** Nothing generates emoji-bearing chat lines
  yet. The adapter (`../adapter/`) is the LLM gateway; add a prompt/contract so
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
  cross-character queueing.
- [ ] **Streaming.** The adapter is non-streaming by design (no partial tool-
  call replay). If streaming is needed later, revisit with idempotency care.

## Process / docs

- [ ] **PR #30 review/merge.** PR #30 is open (4 commits). Awaiting the user's
  review/merge decision.
- [ ] **Audit the embodiment additions** against the story-board format after
  a live run, to confirm no format breakage (the contract is written to avoid
  it, but it is unverified against a real model output).
