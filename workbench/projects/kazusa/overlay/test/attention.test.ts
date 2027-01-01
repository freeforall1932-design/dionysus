import { describe, it, expect } from "vitest";
import { AttentionPolicy } from "../src/attention/policy.ts";
import type { ChatMessage } from "../src/types.ts";

const msg = (over: Partial<ChatMessage> = {}): ChatMessage => ({
  id: "m1",
  chatId: "c",
  direct: false,
  sender: "x",
  text: "hi",
  simTime: 0,
  ...over,
});

describe("AttentionPolicy", () => {
  const policy = new AttentionPolicy();

  it("steers a direct player address immediately, no model call", () => {
    const d = policy.decide(msg({ direct: true }), { busy: true, simTime: 0 });
    expect(d.action).toBe("STEER");
    expect(AttentionPolicy.isCheap(d)).toBe(true);
  });

  it("ignores routine overheard lines while busy (no model call)", () => {
    const d = policy.decide(msg(), { busy: true, simTime: 0 });
    expect(d.action).toBe("IGNORE");
    expect(d.source).toBe("automatic");
  });

  it("defers routine lines while idle (does not wake for gossip)", () => {
    const d = policy.decide(msg(), { busy: false, simTime: 0 });
    expect(d.action).toBe("DEFER");
    expect(d.delayMs).toBeGreaterThan(0);
  });

  it("queues urgent lines while idle for the next turn", () => {
    const d = policy.decide(msg({ text: "help, the ferry is taking on water" }), { busy: false, simTime: 0 });
    expect(d.action).toBe("QUEUE_NEXT");
  });

  it("defers urgent lines while busy (does not interrupt, does not drop)", () => {
    const d = policy.decide(msg({ text: "emergency at the clinic" }), { busy: true, simTime: 0 });
    expect(d.action).toBe("DEFER");
  });
});
