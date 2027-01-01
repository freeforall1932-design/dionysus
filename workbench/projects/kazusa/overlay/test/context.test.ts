import { describe, it, expect } from "vitest";
import { assembleContext, estimateTokens, DEFAULT_TOTAL_CAP } from "../src/context/budget.ts";
import type { ChatMessageRole } from "../src/types.ts";

const msg = (content: string): ChatMessageRole => ({ role: "user", content });

describe("estimateTokens", () => {
  it("is ~4 chars per token", () => {
    expect(estimateTokens("")).toBe(0);
    expect(estimateTokens("abcd")).toBe(1);
    expect(estimateTokens("abcdefgh")).toBe(2);
  });
});

describe("assembleContext", () => {
  it("drops oldest messages to stay within the <=6K total cap", () => {
    const system = "system prompt";
    // Each message is ~2k chars (~500 tokens) so the set genuinely overflows
    // the 6K cap and the drop-oldest path is exercised.
    const many = Array.from({ length: 50 }, (_, i) => msg(`message number ${i} ` + "x".repeat(2_000)));
    const res = assembleContext(system, many, { cap: DEFAULT_TOTAL_CAP });
    expect(res.totalTokens).toBeLessThanOrEqual(DEFAULT_TOTAL_CAP);
    // Newest message is always kept.
    expect(res.messages.at(-1)?.content).toBe(many.at(-1)?.content);
    expect(res.dropped).toBeGreaterThan(0);
    expect(res.infeasible).toBe(false);
  });

  it("flags infeasible when the system prompt alone exceeds the cap", () => {
    const big = "x".repeat(DEFAULT_TOTAL_CAP * 4 + 100);
    const res = assembleContext(big, [msg("hi")], { cap: DEFAULT_TOTAL_CAP });
    expect(res.infeasible).toBe(true);
    expect(res.dropped).toBe(1);
  });

  it("includes the system prompt in the assembled messages", () => {
    const res = assembleContext("SYS", [msg("hello")], { cap: 100 });
    expect(res.messages[0]).toEqual({ role: "system", content: "SYS" });
    expect(res.messages.at(-1)?.content).toBe("hello");
    expect(res.infeasible).toBe(false);
  });

  it("flags infeasible when the newest message alone overflows the cap", () => {
    const huge = msg("x".repeat(10_000));
    const res = assembleContext("SYS", [huge], { cap: 100 });
    expect(res.infeasible).toBe(true);
    expect(res.totalTokens).toBeGreaterThan(100);
  });
});
