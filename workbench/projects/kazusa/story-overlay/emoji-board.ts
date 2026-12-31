/**
 * Minimal emoji-driven live reaction board for Kazusa (wayang kulit flavor).
 *
 * The model, kept deliberately small:
 *   - A chat line is normal text. If it carries an emoji, that emoji *calls*
 *     the speaker's expression + accessory PNG ("the file").
 *   - Nobody looking → the board is off; it's just chat.
 *   - You looking → the board is on; it shows the live frame for the current
 *     line, synced to the chat, with a ghost viewer on the stage.
 *
 * The actual moving-PNG rendering (figure, dialogue, backdrop) is *not*
 * reimplemented here — it already exists in kazusa's scene view. This module
 * is only the logic: the emoji→expression map and the frame computed from one
 * chat line. `scene-bridge.ts` turns a frame into the scene-store events that
 * drive the existing renderer, and `ReactionBoard.tsx` wires it together.
 *
 * Pure and dependency-free, so it is testable offline with
 * `node --experimental-strip-types`.
 */

/** A character in the (mocked) cast. */
export interface CastMember {
  readonly id: string;
  readonly name: string;
  /** Portrait URL per mood; `default` is the fallback. */
  readonly portraits: Readonly<Record<string, string>>;
}

/** The expression + accessory an emoji calls for. */
export interface Expression {
  /** The mood the figure's face shows (resolves a portrait). */
  readonly mood: string;
  /** The accessory PNG the emoji calls ("the file"); absent = no accessory. */
  readonly accessory?: string;
}

/**
 * Emoji → expression/accessory. This is the "conversation calls the file"
 * map: put an emoji in a chat line and it selects the speaker's face and any
 * accessory. `💧` is the requested example: sad/dejected with one big water
 * droplet; `😅` is sheepish/embarrassed.
 */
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

export const NEUTRAL_MOOD = "neutral";

/** Resolve the expression an emoji calls, or undefined if it carries none. */
export function expressionFor(emoji: string | undefined): Expression | undefined {
  if (!emoji) return undefined;
  return EMOJI_EXPRESSIONS[emoji];
}

/**
 * A line of the (mocked) conversation. `text` is what's said; `emoji` (when
 * present) calls the speaker's expression + accessory on the story board.
 */
export interface ChatLine {
  readonly speakerId: string;
  readonly text: string;
  readonly emoji?: string;
}

/** The theatrical frame for one chat line: who speaks, their face, the line. */
export interface ReactionFrame {
  readonly speaker: CastMember;
  /** The mood the figure shows (emoji's mood, else neutral). */
  readonly mood: string;
  /** The accessory the emoji called, if any. */
  readonly accessory: string | undefined;
  /** The line's text. */
  readonly dialogue: string;
  /** True when the line carries an emoji → the board shows it (not plain chat). */
  readonly isStory: boolean;
}

/**
 * Build the reaction frame for a chat line. Pure: no store, no React, no
 * network. A line with no emoji is plain chat (neutral face, no accessory);
 * a line with an emoji is a story-board beat.
 */
export function reactionFrame(
  cast: readonly CastMember[],
  line: ChatLine,
): ReactionFrame {
  const speaker =
    cast.find((member) => member.id === line.speakerId) ?? {
      id: line.speakerId,
      name: line.speakerId,
      portraits: {},
    };
  const expr = expressionFor(line.emoji);
  const mood = expr?.mood ?? NEUTRAL_MOOD;
  return {
    speaker,
    mood,
    accessory: expr?.accessory,
    dialogue: line.text,
    isStory: expr !== undefined,
  };
}
