# Story-mode overlay (wayang kulit flavor)

A **minimal peek-gated storyboard**: the user is the audience. The conversation
is plain chat until the user peeks — then the chat is converted into actual
**file calls** (character PNGs moving/interacting, SFX).

## The model (kept minimal)

- **The user is the viewer.** There is no observer figure on the stage and no
  walking machinery. The user peeks at a part of the city/scene and watches what
  the characters are doing — one character doing something, or two and what's
  going on between them.
- **Nobody looking → plain chat.** When the user is *not* peeking, the
  conversation does **not** trigger any file calls. The conversion is
  client/user-side and gated by the peek — nothing is called, nothing is
  rendered.
- **User peeking → the storyboard converts the chat into file calls.** The
  current line is turned into actual file calls: character PNGs moving (back and
  forth, closing the distance with another character), interacting (smack), and
  SFX (smash) — plus the emoji's expression + accessory "file."

## What's already in kazusa (not reimplemented here)

Kazusa already ships the moving-PNG presentation machinery (Blue Archive-style
visual story): `SceneFigure` (PNG portrait, expression by mood, slide),
`SceneView` (advance, reading mode), `DialogueBox`, `Backdrop`, `DomRenderer`.
The figures and their faces are done. This overlay is the **director**: it
decides *when* to convert chat into file calls and *what* those calls are. It
does not place figures on a stage or model walking — the file calls are the
seam that a real renderer (character PNGs + SFX playback) would consume.

## File calls

A **file call** is one rendering instruction the storyboard emits
(`file-calls.ts`):

| Kind | What it calls | From |
| --- | --- | --- |
| `expression` | a character's face PNG by mood | the line's emoji |
| `accessory` | a character's accessory PNG | the line's emoji |
| `move` | a character PNG moving (back-and-forth, or closing distance to a target) | the line's `action` |
| `interact` | a character interacting with another (e.g. smack) | the line's `action` |
| `sfx` | a sound effect file (e.g. smash) | the line's `action` |

Example — a line with `action: { move: "close-distance", target: "sora", interact: "smack", sfx: "smash" }`
converts (when peeked) to three file calls: the character PNG closes in on Sora,
smack, and the smash SFX plays.

## Files

| File | Role |
| --- | --- |
| `file-calls.ts` | The core: the `FileCall` model, the emoji map, the chat→file-calls converter, and the peek gate (`fileCallsFor`). Pure, testable offline. |
| `PeekBoard.tsx` | The component: the peek on/off gate, plain chat when not peeking, the converted file-call timeline when peeking. |
| `mock-cast.ts` | Mocked cast + a mocked conversation (the "part of the city" being peeked at), with emoji and action beats. |
| `file-calls.test.ts` | Offline tests (no React, no store, no network). |

## Run the tests offline

Node 22 supports TypeScript via `--experimental-strip-types`:

```sh
cd workbench/projects/kazusa/story-overlay
node --experimental-strip-types file-calls.test.ts
```

## Wiring into a live world (not done in the prototype)

`PeekBoard.tsx` is pure over the file-call model, so it runs offline. To make
it live:

1. Point `cast` at the real characters and `lines` at the live chat stream.
2. The peek gate is the user opening the view — when they peek, each incoming
   line is converted into file calls.
3. A real renderer consumes the file calls: `expression`/`accessory` select the
   character's PNG, `move`/`interact` drive `SceneFigure` (or a sprite layer),
   `sfx` plays the sound. This overlay produces the calls; the renderer plays
   them.

The adapter in `../adapter/` (the OpenAI-compatible LLM provider) is what would
generate the emoji/action-bearing chat lines in a real run; this overlay is the
presentation layer that turns them into file calls when the user peeks.
