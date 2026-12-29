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

export class AttentionPolicy {
  /**
   * Deterministic categorical decision. Returns `source: "automatic"` so callers
   * know no model was consulted.
   */
  decide(message: ChatMessage, ctx: AttentionContext): AttentionDecision {
    // Direct player address always engages the character now.
    if (message.direct) {
      return { action: "STEER", delayMs: 0, source: "automatic" };
    }
    // Urgent-looking message (e.g. name mentioned) while idle: queue for turn.
    if (!ctx.busy) {
      return { action: "QUEUE_NEXT", delayMs: 0, source: "automatic" };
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
