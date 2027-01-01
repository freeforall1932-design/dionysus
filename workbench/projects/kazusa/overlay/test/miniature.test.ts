import { describe, expect, it, vi } from "vitest";
import {
  MockProvider,
  NonReplayableCompletionError,
  type ProviderAdapter,
} from "../src/provider/adapter.ts";
import {
  ABYDOS_START,
  abydosMessage,
  createAbydosMiniature,
} from "../src/simulation/miniature.ts";
import type { ActionProposal } from "../src/types.ts";

function directMessage(recipientId: string, text: string, id = "direct"): ReturnType<typeof abydosMessage> {
  return abydosMessage({
    id,
    recipientId,
    direct: true,
    sender: "ari",
    text,
  });
}

describe("Abydos miniature fixture", () => {
  it("keeps three co-located regions and a sparse cast/NPC population", () => {
    const world = createAbydosMiniature();
    expect(world.regions).toHaveLength(3);
    expect(world.characters.filter((c) => !c.background)).toHaveLength(3);
    expect(world.characters.filter((c) => c.background)).toHaveLength(4);
    expect(world.nearbyRegions("plaza").map((r) => r.id)).toEqual(["clinic", "workshop"]);
    expect(world.nearbyRegions("clinic")).toHaveLength(2);
    expect(world.nearbyRegions("workshop")).toHaveLength(2);
    expect(world.charactersInRegion("workshop").map((c) => c.id)).toEqual(["vex-9"]);
    expect(world.characters.map((c) => c.npcKind)).toEqual(expect.arrayContaining([
      "robot-villain",
      "thug",
      "dog-merchant",
      "businessman",
    ]));
  });

  it("keeps routine background chatter deterministic and makes no provider call", async () => {
    const provider = new MockProvider("mock");
    const world = createAbydosMiniature({ provider });
    const result = await world.turn(abydosMessage({
      recipientId: "biscuit",
      direct: false,
      text: "routine plaza gossip",
    }));
    expect(result.busy).toBe(true);
    expect(result.attention.action).toBe("IGNORE");
    expect(result.schedulerUseLlm).toBe(false);
    expect(result.useLlm).toBe(false);
    expect(result.providerCalled).toBe(false);
    expect(provider.recordedRequests()).toHaveLength(0);
  });

  it("steers a direct address to a busy background NPC", async () => {
    const provider = new MockProvider("mock", { content: "Biscuit: yes, I have water." });
    const world = createAbydosMiniature({ provider });
    const result = await world.turn(directMessage(
      "biscuit",
      "Biscuit, do you have water?",
    ));
    expect(result.busy).toBe(true);
    expect(result.attention.action).toBe("STEER");
    expect(result.schedulerUseLlm).toBe(true);
    expect(result.useLlm).toBe(true);
    expect(result.providerCalled).toBe(true);
    expect(provider.recordedRequests()).toHaveLength(1);
    expect(provider.recordedRequests()[0]?.messages.at(-1)?.content).toBe("Biscuit, do you have water?");
  });

  it("queues an urgent active-cast event for a model turn", async () => {
    const provider = new MockProvider("mock");
    const world = createAbydosMiniature({ provider });
    const result = await world.turn(abydosMessage({
      id: "urgent",
      recipientId: "dr-sato",
      sender: "kael",
      direct: false,
      text: "help, fire at the clinic",
    }));
    expect(result.attention.action).toBe("QUEUE_NEXT");
    expect(result.schedulerUseLlm).toBe(true);
    expect(result.useLlm).toBe(true);
    expect(result.providerCalled).toBe(true);
    expect(provider.recordedRequests()).toHaveLength(1);
  });

  it("defers routine active-cast chatter instead of spending a model turn", async () => {
    const provider = new MockProvider("mock");
    const world = createAbydosMiniature({ provider });
    const result = await world.turn(abydosMessage({
      recipientId: "kael",
      direct: false,
      text: "routine plaza gossip",
    }));
    expect(result.attention.action).toBe("DEFER");
    expect(result.useLlm).toBe(false);
    expect(result.providerCalled).toBe(false);
    expect(provider.recordedRequests()).toHaveLength(0);
  });

  it("advances routine leases and returns the next wake time", () => {
    const world = createAbydosMiniature();
    expect(world.nextWake()).toBe(ABYDOS_START + 120_000);
    world.advance(120_000);
    expect(world.scheduler.isActive("bolt", world.clock.snapshot().simTime)).toBe(false);
    expect(world.nextWake()).toBe(ABYDOS_START + 300_000);
  });

  it("dilates interaction time and defers a burst beyond the request budget", async () => {
    const provider = new MockProvider("slow", { latencyMs: 20 });
    const world = createAbydosMiniature({ provider, maxConcurrentRequests: 1 });
    world.clock.triggerInteraction();
    world.advance(1_000);
    expect(world.clock.snapshot().simTime).toBe(ABYDOS_START + 400);
    const [first, second] = await Promise.all([
      world.turn(directMessage("kael", "first", "first")),
      world.turn(directMessage("dr-sato", "second", "second")),
    ]);
    expect([first.providerCalled, second.providerCalled].filter(Boolean)).toHaveLength(1);
    expect([first, second].some((r) => r.deferred)).toBe(true);
    expect(provider.recordedRequests()).toHaveLength(1);
    world.clock.endTurn();
    expect(world.clock.snapshot().speed).toBe(1);
  });

  it("compacts context while retaining the latest message", async () => {
    const provider = new MockProvider("mock", { content: "reply" });
    const world = createAbydosMiniature({ provider, contextCap: 55 });
    let latest;
    for (let i = 0; i < 3; i += 1) {
      latest = await world.turn(directMessage(
        "kael",
        `message ${i} ${"x".repeat(80)}`,
        `context-${i}`,
      ));
    }
    expect(latest?.context?.dropped).toBeGreaterThan(0);
    expect(latest?.context?.infeasible).toBe(false);
    expect(latest?.context?.totalTokens).toBeLessThanOrEqual(55);
    expect(provider.recordedRequests().at(-1)?.messages.at(-1)?.content).toContain("message 2");
  });

  it("retries a rate-limited turn with injected backoff", async () => {
    const provider = new MockProvider("flaky", {
      failWith429OnCall: 1,
      retryAfterMs: 25,
    });
    const sleep = vi.fn(async () => {});
    const world = createAbydosMiniature({ provider, sleep });
    const result = await world.turn(directMessage("kael", "hello"));
    expect(result.providerCalled).toBe(true);
    expect(provider.recordedRequests()).toHaveLength(2);
    expect(sleep).toHaveBeenCalledWith(25);
  });

  it("does not replay a partial provider completion", async () => {
    const chat = vi.fn(async () => {
      throw new NonReplayableCompletionError("partial stream");
    });
    const provider: ProviderAdapter = { id: "partial", chat };
    const world = createAbydosMiniature({ provider, sleep: async () => {} });
    await expect(world.turn(directMessage("kael", "hello"))).rejects.toBeInstanceOf(
      NonReplayableCompletionError,
    );
    expect(chat).toHaveBeenCalledTimes(1);
  });

  it("requires approval for sensitive mutations and audits a signed commit", () => {
    const world = createAbydosMiniature({ conflictWindowMs: 5_000 });
    const proposal: ActionProposal = {
      id: "mutation-1",
      characterId: "kael",
      tool: "send_message",
      args: { entity: "plaza", text: "Meet at the clinic." },
      simTime: ABYDOS_START,
    };
    expect(world.propose(proposal).status).toBe("rejected");
    const pending = world.propose({ ...proposal, id: "mutation-2" }, true);
    expect(pending.status).toBe("pending");
    expect(world.commit("mutation-2").status).toBe("applied");
    expect(world.auditLog()).toHaveLength(2);

    const first = world.propose({
      ...proposal,
      id: "mutation-3",
      tool: "reflect",
      args: { entity: "plaza" },
    });
    const conflict = world.propose({
      ...proposal,
      id: "mutation-4",
      tool: "reflect",
      args: { entity: "plaza", text: "different" },
    });
    expect(first.status).toBe("pending");
    expect(conflict.rejectReason).toMatch(/conflicting/);
  });
});
