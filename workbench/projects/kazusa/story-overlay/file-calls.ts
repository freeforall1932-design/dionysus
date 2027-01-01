/**
 * Minimal "peek" storyboard: converts a chat line into file calls — but only
 * when the user is looking (peeking).
 *
 * The metaphor: the program has a city/scene where characters chat. The user
 * is the audience — they peek at a part of the scene and watch what the
 * characters are doing (one character doing something, or two and what's going
 * on between them).
 *
 *   - Nobody looking (not peeking): it's just plain chat. The chat does NOT
 *     trigger any file calls — the conversion is client/user-side, gated by the
 *     peek. Nothing is rendered, nothing is called.
 *   - User looking (peeking): the storyboard converts the chat into actual
 *     file calls — character PNGs moving (back and forth, closing the distance
 *     with another character), interacting (smack), and SFX (smash) — plus the
 *     emoji's expression + accessory "file."
 *
 * This module is the core logic only: the file-call model, the emoji map, and
 * the chat→file-calls converter gated by the peek. Pure and dependency-free,
 * testable offline with `node --experimental-strip-types`. The actual PNG/SFX
 * rendering is downstream — in a real run these file calls drive the existing
 * renderer (character PNGs + SFX playback); the prototype shows the converted
 * calls as a timeline, not a rendered stage. No walking machinery, no figure
 * placed on a stage, no observer figure — the user is the viewer.
 */

/** A single rendering instruction the storyboard emits — a "file call." */
export type FileCall =
  /** A character's face PNG, by mood (the emoji's expression). */
  | { readonly kind: "expression"; readonly character: string; readonly mood: string }
  /** A character's accessory PNG (the emoji's accessory). */
  | { readonly kind: "accessory"; readonly character: string; readonly accessory: string }
  /** A character PNG moving (back-and-forth, or closing the distance to a target). */
  | { readonly kind: "move"; readonly character: string; readonly move: string; readonly target?: string }
  /** A character interacting with another (e.g. smack). */
  | { readonly kind: "interact"; readonly character: string; readonly action: string; readonly target?: string }
  /** A sound effect file played (e.g. smash). */
  | { readonly kind: "sfx"; readonly name: string };

/**
 * An action described in a chat line, converted to move/interact/sfx file
 * calls when the user is looking.
 */
export interface Action {
  /** How the character PNG moves: back-and-forth, or closing the distance. */
  readonly move?: string;
  /** The other character the move/interaction targets. */
  readonly target?: string;
  /** The interaction (e.g. "smack"). */
  readonly interact?: string;
  /** The SFX to play (e.g. "smash"). */
  readonly sfx?: string;
}

/**
 * A chat line. `text` is what's said. `emoji` (when present) calls the
 * speaker's expression + accessory "file." `action` (when present) describes
 * movement/interaction that the storyboard renders as file calls when peeked.
 */
export interface ChatLine {
  readonly speakerId: string;
  readonly text: string;
  readonly emoji?: string;
  readonly action?: Action;
}

/** A character, for resolving display names (the file calls use ids). */
export interface CastMember {
  readonly id: string;
  readonly name: string;
}

/** The emoji → expression/accessory map. The "conversation calls the file." */
export interface Expression {
  readonly mood: string;
  readonly accessory?: string;
}

export const EMOJI_EXPRESSIONS: Readonly<Record<string, Expression>> = {
  "💧": { mood: "sad", accessory: "water-droplet" },
  "😅": { mood: "embarrassed", accessory: "sheepish-sweat" },
  "😂": { mood: "happy", accessory: "tears-of-joy" },
  "😢": { mood: "sad", accessory: "tears" },
  "😠": { mood: "angry", accessory: "anger-mark" },
  "😰": { mood: "anxious", accessory: "sweat" },
  "😌": { mood: "calm" },
  "😴": { mood: "sleepy", accessory: "zzz" },
};

/**
 * Normalize an emoji for map lookup: strip the VS16 variation selector and
 * skin-tone modifiers, so "😂️" (😂 + VS16) and "😂🏽" resolve like "😂".
 */
export function normalizeEmoji(emoji: string): string {
  return emoji.replace(/\uFE0F/g, "").replace(/[\u{1F3FB}-\u{1F3FF}]/gu, "");
}

/**
 * Resolve the expression an emoji calls, or undefined if it carries none.
 * Accepts a standalone emoji (with or without VS16 / skin tone) or a chat
 * line with an embedded emoji such as "lol 😂".
 */
export function expressionFor(emoji: string | undefined): Expression | undefined {
  if (!emoji) return undefined;
  const normalized = normalizeEmoji(emoji);
  const direct = EMOJI_EXPRESSIONS[normalized];
  if (direct) return direct;
  for (const ch of normalized) {
    const hit = EMOJI_EXPRESSIONS[ch];
    if (hit) return hit;
  }
  return undefined;
}

/**
 * The chat line at `index`, clamped to the available range. Returns
 * `undefined` for an empty scene (callers must handle it — indexing
 * `lines[-1]` on an empty array previously crashed the peek board).
 */
export function lineAt(lines: readonly ChatLine[], index: number): ChatLine | undefined {
  if (lines.length === 0) return undefined;
  return lines[Math.max(0, Math.min(index, lines.length - 1))];
}

/**
 * Index of the next line spoken by `speakerId` after `index`, wrapping around.
 * Cast-strip clicks cycle through a character's beats instead of always
 * jumping to their first line. Returns -1 if the speaker has no lines.
 */
export function nextLineFor(
  lines: readonly ChatLine[],
  index: number,
  speakerId: string,
): number {
  if (lines.length === 0) return -1;
  const from = Math.max(0, Math.min(index, lines.length - 1));
  for (let step = 1; step <= lines.length; step++) {
    const i = (from + step) % lines.length;
    if (lines[i]?.speakerId === speakerId) return i;
  }
  return -1;
}

/**
 * Convert one chat line into file calls. This is the storyboard's conversion —
 * it runs only when the user is looking (see `fileCallsFor`). The emoji calls
 * expression/accessory files; the action calls move/interact/sfx files.
 */
export function toFileCalls(line: ChatLine): FileCall[] {
  const calls: FileCall[] = [];

  // Explicit emoji wins; otherwise scan `text` for an embedded emoji.
  const expr = expressionFor(line.emoji ?? line.text);
  if (expr) {
    calls.push({ kind: "expression", character: line.speakerId, mood: expr.mood });
    if (expr.accessory) {
      calls.push({ kind: "accessory", character: line.speakerId, accessory: expr.accessory });
    }
  }

  const action = line.action;
  if (action) {
    if (action.move) {
      calls.push({ kind: "move", character: line.speakerId, move: action.move, target: action.target });
    }
    if (action.interact) {
      calls.push({
        kind: "interact",
        character: line.speakerId,
        action: action.interact,
        target: action.target,
      });
    }
    if (action.sfx) {
      calls.push({ kind: "sfx", name: action.sfx });
    }
  }

  return calls;
}

/**
 * The peek gate. When the user is **not** looking, no file calls are triggered
 * — the chat is plain, client/user-side, and nothing is converted or called.
 * When the user **is** looking, the line is converted into file calls.
 */
export function fileCallsFor(line: ChatLine, looking: boolean): FileCall[] {
  return looking ? toFileCalls(line) : [];
}

/** A human-readable line for a file call, for the storyboard timeline. */
export function describeFileCall(
  call: FileCall,
  names: Readonly<Record<string, string>>,
): string {
  const who = (id: string) => names[id] ?? id;
  switch (call.kind) {
    case "expression":
      return `${who(call.character)} — face: ${call.mood}`;
    case "accessory":
      return `${who(call.character)} — ${call.accessory}`;
    case "move":
      return call.target
        ? `${who(call.character)} closes in on ${who(call.target)} (${call.move})`
        : `${who(call.character)} moves ${call.move}`;
    case "interact":
      return call.target
        ? `${who(call.character)} ${call.action} ${who(call.target)}`
        : `${who(call.character)} ${call.action}`;
    case "sfx":
      return `SFX: ${call.name}`;
  }
}
