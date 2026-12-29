import { describe, it, expect } from "vitest";
import { NpcScheduler, type ActivityLease } from "../src/npc/scheduler.ts";
import type { CharacterConfig, ChatMessage } from "../src/types.ts";

const lease = (over: Partial<ActivityLease> = {}): ActivityLease => ({
  characterId: "npc-1",
  type: "sleeping",
  startAt: 1_000,
  endAt: 10_000,
  description: "asleep",
  ...over,
});

describe("NpcScheduler", () => {
  it("reports active only within the lease window", () => {
    const s = new NpcScheduler();
    s.start(lease());
    expect(s.isActive("npc-1", 500)).toBe(false);
    expect(s.isActive("npc-1", 5_000)).toBe(true);
    expect(s.isActive("npc-1", 10_000)).toBe(false);
  });

  it("nextWake returns the soonest lease end after simTime", () => {
    const s = new NpcScheduler();
    s.start(lease({ characterId: "a", endAt: 9_000 }));
    s.start(lease({ characterId: "b", endAt: 7_000 }));
    expect(s.nextWake(0)).toBe(7_000);
    expect(s.nextWake(8_000)).toBe(9_000);
    expect(s.nextWake(9_500)).toBeNull();
  });

  it("keeps background NPCs deterministic unless directly addressed", () => {
    const s = new NpcScheduler();
    const bg: CharacterConfig = { id: "npc-1", name: "N", background: true };
    const active: CharacterConfig = { id: "hero", name: "H", background: false };
    const routine: ChatMessage = { id: "m1", chatId: "c", direct: false, sender: "x", text: "hi", simTime: 0 };
    const direct: ChatMessage = { ...routine, direct: true };
    expect(s.shouldUseLlm(bg, routine)).toBe(false);
    expect(s.shouldUseLlm(bg, direct)).toBe(true);
    expect(s.shouldUseLlm(active, routine)).toBe(true);
  });
});
