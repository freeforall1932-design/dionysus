/**
 * Bridge from a reaction frame to the kazusa scene store's event stream.
 *
 * This is the seam that makes the overlay *reuse* the existing scene view
 * instead of building a parallel renderer. The live scene view works like this:
 * a director feeds `SceneEvent`s into `applySceneEvent(chatId, event)`, and
 * `SceneFigure` / `DialogueBox` / `Backdrop` all render *from the scene store*
 * the events mutate. So a story-board frame is delivered by emitting the same
 * events a live director would — a `look` event for the speaker's mood, a
 * `message` event for the line, a `members` event to put the speaker and the
 * ghost viewer on the stage.
 *
 * `frameToEvents` is pure: no React, no store, no network — testable offline
 * with `node --experimental-strip-types`. `ReactionBoard` feeds the events it
 * returns into the real `applySceneEvent`.
 */

import type { ReactionFrame } from "./emoji-board.ts";

/**
 * The subset of kazusa's `SceneEvent` that the overlay emits, shaped exactly
 * like the real ones (`lib/scene/director.ts`): a `look` for the speaker's
 * face, a `message` for the line, and `members` to place the speaker + ghost
 * viewer on the stage. Kept local so this module stays dependency-free and
 * offline-testable; `ReactionBoard` passes them straight to `applySceneEvent`,
 * which accepts the real union.
 */
export type StorySceneEvent =
  | { readonly type: "look"; readonly id: string; readonly look: { readonly mood?: string } }
  | {
      readonly type: "message";
      readonly message: {
        readonly id: string;
        readonly requestId: string;
        readonly sequence: number;
        readonly senderId: string;
        readonly senderName: string;
        readonly text: string;
        readonly type?: "speech" | "action";
        readonly timestamp: number;
      };
      readonly at: number;
    }
  | {
      readonly type: "members";
      readonly members: readonly string[];
      readonly placeId?: string;
    };

/**
 * Convert one reaction frame into the scene events that make the existing
 * scene view show it. The order matters: `members` places the speaker and the
 * ghost viewer on the stage, `look` sets the speaker's face, then `message`
 * reveals the line (mirroring how a live line is committed).
 */
export function frameToEvents(
  frame: ReactionFrame,
  at: number,
  ghostId: string,
): StorySceneEvent[] {
  return [
    {
      type: "members",
      // The speaker, plus the ghost viewer who walked up to watch.
      members: [frame.speaker.id, ghostId],
    },
    {
      type: "look",
      id: frame.speaker.id,
      look: { mood: frame.mood === "neutral" ? undefined : frame.mood },
    },
    {
      type: "message",
      message: {
        id: `story-${frame.speaker.id}-${at}`,
        requestId: `story-${frame.speaker.id}-${at}`,
        sequence: 1,
        senderId: frame.speaker.id,
        senderName: frame.speaker.name,
        text: frame.dialogue,
        type: "speech",
        timestamp: at,
      },
      at,
    },
  ];
}
