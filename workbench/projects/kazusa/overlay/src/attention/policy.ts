/**
 * Categorical attention policy (no per-event model call).
 *
 * Kazusa's AttentionAction = STEER | QUEUE_NEXT | DEFER | IGNORE. The cheap
 * path is a deterministic categorical decision: routine overheard lines in
 * person are ignored/deferred, and model attention is reserved for direct
 * address or urgent events. This module implements that deterministic path so a
 * yes/no model call is never made for every routine stimulus.
 */

import type { AttentionDecision, ChatMessage, SimTime } from "../types.ts";

export interface AttentionContext {
  /** The character is currently mid-activity (lease active). */
  readonly busy: boolean;
  readonly simTime: SimTime;
}

/** Keywords that mark a non-direct message as urgent (needs a turn soon). */
const URGENT_HINTS = [
  "help", "emergency", "fire", "flood", "danger", "urgent", "hurt",
  "injured", "attack", "stop", "water", "drowning", "collapse",
];

function isUrgent(message: ChatMessage): boolean {
  const text = message.text.toLowerCase();
  return URGENT_HINTS.some((h) => new RegExp(`\\b${h}\\b`).test(text));
}

export class AttentionPolicy {
  /**
   * Deterministic categorical decision. Returns `source: "automatic"` so callers
   * know no model was consulted.
   *
   * - direct → STEER now.
   * - idle + urgent → QUEUE_NEXT (turn this tick).
   * - idle + routine → DEFER (reconsider next tick; don't wake for gossip).
   * - busy + urgent → DEFER briefly (don't interrupt, but don't drop).
   * - busy + routine → IGNORE.
   */
  decide(message: ChatMessage, ctx: AttentionContext): AttentionDecision {
    // Direct player address always engages the character now.
    if (message.direct) {
      return { action: "STEER", delayMs: 0, source: "automatic" };
    }
    const urgent = isUrgent(message);
    if (!ctx.busy) {
      if (urgent) {
        return { action: "QUEUE_NEXT", delayMs: 0, source: "automatic" };
      }
      return {
        action: "DEFER",
        delayMs: 30_000,
        source: "automatic",
        note: "routine overheard line while idle: defer to next tick",
      };
    }
    if (urgent) {
      return {
        action: "DEFER",
        delayMs: 5_000,
        source: "automatic",
        note: "urgent line while busy: defer until activity ends",
      };
    }
    // Routine overheard line while busy: ignore, do not interrupt the activity.
    return {
      action: "IGNORE",
      delayMs: 0,
      source: "automatic",
      note: "routine overheard line while busy",
    };
  }

  /** True when the decision resolved without consulting a model. */
  static isCheap(d: AttentionDecision): boolean {
    return d.source === "automatic";
  }
}
