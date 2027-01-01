"use client";
/**
 * Minimal "peek" storyboard — the user is the audience.
 *
 * The metaphor: the program has a city/scene where characters chat. The user
 * peeks at a part of the scene and watches what the characters are doing.
 *
 *   - Not peeking (nobody looking): plain chat. The conversation does NOT
 *     trigger any file calls — the conversion is client/user-side and gated by
 *     the peek. Nothing is called, nothing is rendered.
 *   - Peeking (the user looking): the storyboard converts the current chat
 *     line into actual file calls — character PNGs moving, interacting, and
 *     SFX — plus the emoji's expression/accessory "file." The converted calls
 *     are shown as a timeline.
 *
 * There is no observer figure on the stage and no walking machinery: the user
 * IS the viewer. The file calls are the seam — in a real run they drive the
 * existing renderer (character PNGs + SFX playback); this prototype shows the
 * converted calls as a timeline. The cast and conversation are injected
 * (mocked), so the logic runs and is testable offline.
 */

import { useCallback, useMemo, useState } from "react";

import {
  fileCallsFor,
  describeFileCall,
  lineAt,
  nextLineFor,
  type CastMember,
  type ChatLine,
} from "./file-calls.ts";

export interface PeekBoardProps {
  /** The (mocked) cast in the scene the user peeks at. */
  cast: readonly CastMember[];
  /** The (mocked) conversation — the "part of the city" being peeked at. */
  lines: readonly ChatLine[];
}

/**
 * The peek board. `peeking` is the "is the user looking" gate: off = plain
 * chat (no file calls), on = the storyboard converts the current line into
 * file calls and shows them as a timeline. Advance moves to the next chat line.
 */
export function PeekBoard({ cast, lines }: PeekBoardProps) {
  const [peeking, setPeeking] = useState(false);
  const [index, setIndex] = useState(0);
  // lineAt returns undefined for an empty scene (indexing lines[-1] on an
  // empty array previously crashed the board); render an empty state instead.
  const line = lineAt(lines, index);
  const names = useMemo(
    () => Object.fromEntries(cast.map((m) => [m.id, m.name])),
    [cast],
  );
  const calls = line ? fileCallsFor(line, peeking) : [];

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
    <div className="peek-board relative flex h-full w-full flex-col">
      {/* Title bar: the peek on/off gate ("is the user looking"). */}
      <div className="flex items-center justify-between border-b border-white/10 bg-black/30 px-4 py-2">
        <span className="text-sm font-medium text-white/80">
          {peeking
            ? `Peek · line ${index + 1}/${lines.length}`
            : "Chat (nobody looking)"}
        </span>
        <button
          type="button"
          onClick={() => setPeeking((p) => !p)}
          className="rounded bg-white/10 px-3 py-1 text-xs text-white/80 hover:bg-white/20"
        >
          {peeking ? "Stop peeking" : "Peek at scene"}
        </button>
      </div>

      {/* The chat, or the converted file-call timeline. */}
      <div className="relative flex-1 overflow-auto p-4">
        {!line ? (
          <p className="text-sm text-white/60">(no lines in this scene)</p>
        ) : peeking ? (
          calls.length === 0 ? (
            <p className="text-sm text-white/60">
              (this line has no emoji or action — nothing to convert)
            </p>
          ) : (
            <ol className="space-y-1">
              {calls.map((call, i) => (
                <li
                  key={i}
                  className="rounded-lg bg-white/5 px-3 py-1.5 font-mono text-xs text-white/80"
                >
                  {describeFileCall(call, names)}
                </li>
              ))}
            </ol>
          )
        ) : (
          <div className="max-w-md rounded-xl bg-black/40 p-4 text-white/90">
            <p className="text-sm">{line.text}</p>
            <p className="mt-2 text-xs text-white/50">{names[line.speakerId] ?? line.speakerId}</p>
          </div>
        )}
      </div>

      {/* Cast strip: cycle to a character's next line. */}
      <div className="flex gap-2 overflow-x-auto border-t border-white/10 bg-black/30 px-4 py-2">
        {cast.map((member) => (
          <button
            key={member.id}
            type="button"
            onClick={() => {
              const beat = nextLineFor(lines, index, member.id);
              if (beat >= 0) goTo(beat);
            }}
              className={`shrink-0 rounded-lg px-3 py-1 text-xs ${
              line?.speakerId === member.id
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

export default PeekBoard;
