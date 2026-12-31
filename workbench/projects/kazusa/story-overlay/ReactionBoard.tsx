"use client";
/**
 * Minimal emoji-driven live reaction board (wayang kulit flavor) — built on
 * top of kazusa's existing scene view, reusing it rather than replacing it.
 *
 * How it works, kept small:
 *   - The conversation is normal chat. A line with an emoji calls that
 *     speaker's expression + accessory (the "file").
 *   - Board OFF (nobody looking): just the chat text, no stage.
 *   - Board ON (you looking): the live story board for the current line, synced
 *     to the chat, with a god that peeks in to watch the character's chat.
 *
 * Reuse, not reimplementation: the board does NOT draw figures or panels itself.
 * It turns the current line's frame into the same `SceneEvent`s a live
 * director emits and feeds them into `applySceneEvent`, then renders the real
 * `SceneView` — which draws `SceneFigure` (PNG portrait, walk-in, slide,
 * expression-by-mood), `DialogueBox` (speaker plate + reveal), and `Backdrop`
 * from the scene store the events mutate. The god peeker is just another
 * figure on that stage.
 *
 * The cast and the conversation are injected (mocked), so the logic runs and
 * is testable offline with no live world. The component itself needs the
 * kazusa runtime (scene store, hooks) to render — as the live scene view does.
 */

import { useCallback, useEffect, useMemo, useState } from "react";

import { SceneView } from "@/features/world/scene/scene-view";
import { applySceneEvent } from "@/lib/live/scene-state";
import { reactionFrame, type CastMember, type ChatLine } from "./emoji-board.ts";
import { frameToEvents } from "./scene-bridge.ts";

export interface ReactionBoardProps {
  /** The (mocked) cast available to the board. */
  cast: readonly CastMember[];
  /** The (mocked) conversation; the board syncs to the current line. */
  lines: readonly ChatLine[];
  /** The god peeker's cast member (peeks in when the board is on). */
  peeker: CastMember;
  /** Synthetic chat id for the story-board scene. */
  chatId?: string;
}

/**
 * The theatrical reaction board. `boardOn` is the "is anyone looking" switch:
 * off = plain chat, on = live story board synced to the current line, with the
 * god peeker on the stage. Advance moves to the next chat line (the same
 * click / Enter / Space / → the live scene view uses).
 */
export function ReactionBoard({
  cast,
  lines,
  peeker,
  chatId = "story-board",
}: ReactionBoardProps) {
  const [boardOn, setBoardOn] = useState(false);
  const [index, setIndex] = useState(0);
  const line = lines[Math.min(index, lines.length - 1)];
  const frame = useMemo(() => reactionFrame(cast, line), [cast, line]);
  const at = Date.now();

  // Feed the frame into the scene store as the same events a live director
  // would. SceneView + SceneFigure + DialogueBox render from that store.
  useEffect(() => {
    if (!boardOn) return;
    for (const event of frameToEvents(frame, at, peeker.id)) {
      applySceneEvent(chatId, event);
    }
  }, [boardOn, frame, peeker.id, chatId, at]);

  const advance = useCallback(() => {
    setIndex((i) => Math.min(i + 1, lines.length - 1));
  }, [lines.length]);

  const goTo = useCallback(
    (i: number) => {
      setIndex(Math.max(0, Math.min(i, lines.length - 1)));
    },
    [lines.length],
  );

  return (
    <div className="reaction-board relative flex h-full w-full flex-col">
      {/* Title bar: the on/off switch ("is anyone looking"). */}
      <div className="flex items-center justify-between border-b border-white/10 bg-black/30 px-4 py-2">
        <span className="text-sm font-medium text-white/80">
          {boardOn
            ? `Story board · line ${index + 1}/${lines.length}`
            : "Chat"}
        </span>
        <button
          type="button"
          onClick={() => setBoardOn((on) => !on)}
          className="rounded bg-white/10 px-3 py-1 text-xs text-white/80 hover:bg-white/20"
        >
          {boardOn ? "Hide board" : "Look at board"}
        </button>
      </div>

      {/* The stage / the chat. */}
      <div className="relative flex-1">
        {boardOn ? (
          <SceneView
            chat={{ id: chatId, name: "Story board", placeId: undefined }}
            onAdvance={frame.isStory ? advance : undefined}
            advanceable={frame.isStory && index < lines.length - 1}
            voice={false}
          />
        ) : (
          <div className="flex h-full items-center justify-center p-6">
            <div className="max-w-md rounded-xl bg-black/40 p-4 text-white/90">
              <p className="text-sm">{frame.dialogue}</p>
              {frame.isStory && (
                <p className="mt-2 text-xs text-white/50">
                  {frame.speaker.name}
                  {frame.accessory ? ` · ${frame.accessory}` : ""}
                </p>
              )}
            </div>
          </div>
        )}
      </div>

      {/* Cast strip: jump to a character's next line. */}
      <div className="flex gap-2 overflow-x-auto border-t border-white/10 bg-black/30 px-4 py-2">
        {cast.map((member) => (
          <button
            key={member.id}
            type="button"
            onClick={() => {
              const beat = lines.findIndex((l) => l.speakerId === member.id);
              if (beat >= 0) goTo(beat);
            }}
            className={`shrink-0 rounded-lg px-3 py-1 text-xs ${
              frame.speaker.id === member.id
                ? "bg-white/25 text-white"
                : "bg-white/10 text-white/60 hover:bg-white/20"
            }`}
          >
            {member.name}
          </button>
        ))}
      </div>
    </div>
  );
}

export default ReactionBoard;
