/**
 * Total-context budget policy (<= 6K tokens).
 *
 * Kazusa's `maxContextTokens` defaults to 64_000 (min 16_000) and `tailTokens`
 * is a fixed 6_000 chat tail — neither is a true <=6K TOTAL cap. A real small
 * policy requires custom compaction (research 2026-12-24). This module enforces
 * a hard total cap by dropping oldest messages first, and refuses to silently
 * truncate the system prompt when even that would not fit.
 */

import type { ChatMessageRole } from "../types.ts";

/**
 * Shared token estimate: ceil(len(text) / 4), min 1 for non-empty text.
 * Matches `estimate_tokens` in adapter/llm.py. Dependency-free; the provider
 * enforces the true count.
 */
export function estimateTokens(text: string): number {
  return Math.ceil(text.length / 4);
}

/**
 * Estimate a full request (message content + tool definitions), including
 * multimodal/JSON content. Matches `estimate_request_tokens` in
 * adapter/llm.py.
 */
export function estimateMessagesTokens(
  messages: readonly { readonly content: unknown }[],
  tools?: readonly unknown[],
): number {
  let total = 0;
  for (const m of messages) {
    const text = typeof m.content === "string" ? m.content : JSON.stringify(m.content);
    total += estimateTokens(text);
  }
  if (tools && tools.length > 0) total += estimateTokens(JSON.stringify(tools));
  return total;
}

export const DEFAULT_TOTAL_CAP = 6_000;

export interface AssembleResult {
  readonly messages: ChatMessageRole[];
  readonly totalTokens: number;
  readonly dropped: number;
  /** True when the system prompt alone exceeds the cap (hard infeasible). */
  readonly infeasible: boolean;
}

export function assembleContext(
  system: string,
  messages: readonly ChatMessageRole[],
  opts: { cap?: number } = {},
): AssembleResult {
  const cap = opts.cap ?? DEFAULT_TOTAL_CAP;
  const sysTokens = estimateTokens(system);
  if (sysTokens > cap) {
    return { messages: [{ role: "system", content: system }], totalTokens: sysTokens, dropped: messages.length, infeasible: true };
  }
  let budget = cap - sysTokens;
  const kept: ChatMessageRole[] = [];
  // Keep newest first by iterating from the end; never drop the final message.
  for (let i = messages.length - 1; i >= 0; i--) {
    const m = messages[i]!;
    const t = estimateTokens(m.content);
    if (kept.length > 0 && budget - t < 0) break; // keep at least the newest
    kept.unshift(m);
    budget -= t;
  }
  const total = sysTokens + kept.reduce((s, m) => s + estimateTokens(m.content), 0);
  // The system prompt is part of the assembled context: callers must not
  // lose it. If even the newest message overflows the cap, flag infeasible
  // instead of silently returning an over-cap context.
  const assembled: ChatMessageRole[] = [{ role: "system", content: system }, ...kept];
  return {
    messages: assembled,
    totalTokens: total,
    dropped: messages.length - kept.length,
    infeasible: total > cap,
  };
}
