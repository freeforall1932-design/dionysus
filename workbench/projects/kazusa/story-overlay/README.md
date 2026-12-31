# Story-mode overlay (wayang kulit flavor)

A **minimal emoji-driven live reaction board** built *on top of* kazusa's
existing scene view. It reuses the scene renderer rather than replacing it.

## What's already in kazusa (not reimplemented here)

Kazusa already ships the whole moving-PNG presentation layer (Blue Archive-style
visual story): `SceneFigure` (PNG portrait on a floor line, walk-in/out, slide,
dim when not speaking, **expression by mood** via `pickPortrait`), `SceneView`
(advance on click / Space / Enter / →, reading mode, backlog, voice),
`DialogueBox` (speaker plate + reveal), `Backdrop`, and `DomRenderer`. The
example world Kivotos is a Blue Archive world. **The figures moving and changing
faces are done.** What's missing is the *director*: who's on stage, what face
they wear, when the board is "on." That's this overlay.

## The model (kept minimal)

- **The conversation calls the file.** A chat line is normal text. If it carries
  an emoji, that emoji selects the speaker's **expression + accessory** PNG —
  the "file." Examples: `💧` → sad/dejected with one big water droplet;
  `😅` → sheepish/embarrassed. (`emoji-board.ts`)
- **Nobody looking → normal chat.** Board off: just the text, no stage.
- **You looking → live story board.** Board on: the live frame for the current
  chat line, synced to the chat, with a **ghost viewer** who walked up to watch.

## How it reuses the scene view

The board does **not** draw figures or panels itself. It turns the current
line's frame into the same `SceneEvent`s a live director emits and feeds them
into `applySceneEvent(chatId, event)` via `scene-bridge.ts`, then renders the
real `SceneView` — which draws `SceneFigure`, `DialogueBox`, and `Backdrop`
from the scene store the events mutate. The ghost viewer is just another figure
on that stage. No parallel renderer.

## Files

| File | Role |
| --- | --- |
| `emoji-board.ts` | The emoji → expression/accessory map + the frame computed from one chat line. Pure, the core logic. |
| `scene-bridge.ts` | Maps a `ReactionFrame` to the scene-store `SceneEvent`s. The reuse seam. |
| `ReactionBoard.tsx` | The component: board on/off switch, live sync to the current line, ghost viewer, advance. Reuses `SceneView`. |
| `mock-cast.ts` | Mocked cast + ghost viewer + a mocked conversation (the "current chat"). |
| `emoji-board.test.ts`, `scene-bridge.test.ts` | Offline tests (no React, no store, no network). |

## Run the tests offline

Node 22 supports TypeScript via `--experimental-strip-types`:

```sh
cd workbench/projects/kazusa/story-overlay
node --experimental-strip-types emoji-board.test.ts
node --experimental-strip-types scene-bridge.test.ts
```

## Wiring into a live world (not done in the prototype)

`ReactionBoard.tsx` needs the kazusa runtime (scene store, hooks, `SceneView`)
to render, exactly as the live scene view does. To make it live:

1. Point `cast` at the real characters and `lines` at the live chat stream
   (each incoming message with an emoji becomes a board beat).
2. Give the ghost viewer a real translucent portrait.
3. The `applySceneEvent` calls in the component then drive the real scene, and
   `SceneFigure`/`DialogueBox` render it — the same components the live scene
   view uses.

The adapter in `../adapter/` (the OpenAI-compatible LLM provider) is what would
generate the emoji-bearing chat lines in a real run; this overlay is the
presentation layer that turns them into the story board.
