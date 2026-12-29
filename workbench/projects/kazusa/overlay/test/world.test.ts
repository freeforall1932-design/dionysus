import { describe, it, expect } from "vitest";
import { WorldValidator, defaultSigner, SENSITIVE_TOOLS } from "../src/world/validation.ts";
import type { ActionProposal } from "../src/types.ts";

const proposal = (over: Partial<ActionProposal> = {}): ActionProposal => ({
  id: "p1",
  characterId: "hero",
  tool: "send_message",
  args: { entity: "room-1", text: "hi" },
  simTime: 1000,
  ...over,
});

describe("WorldValidator", () => {
  it("rejects a sensitive tool without a signature", () => {
    const v = new WorldValidator();
    const m = v.validate(proposal(), 1000);
    expect(m.status).toBe("rejected");
    expect(m.rejectReason).toMatch(/signature/);
  });

  it("accepts a sensitive tool with a valid signature, then commits it", () => {
    const signer = defaultSigner("secret");
    const v = new WorldValidator({ signer });
    const p = proposal();
    const signed: ActionProposal = { ...p, signature: signer(`${p.characterId}|${p.tool}|${JSON.stringify(p.args)}|${p.simTime}`) };
    // Use the validator's own canonical signing by recomputing via the same canonical form.
    const canonical = JSON.stringify({ characterId: p.characterId, tool: p.tool, args: p.args, simTime: p.simTime });
    const good: ActionProposal = { ...p, signature: signer(canonical) };
    const m = v.validate(good, 1000);
    expect(m.status).toBe("pending");
    const committed = v.commit("p1", 1100);
    expect(committed.status).toBe("applied");
    expect(committed.appliedAt).toBe(1100);
    expect(v.auditLog().length).toBe(1);
  });

  it("rejects a second pending mutation that conflicts on the same entity/tool", () => {
    const v = new WorldValidator({ conflictWindowMs: 5_000 });
    // Use a non-sensitive tool so the signature check does not shadow the test.
    const first = proposal({ id: "a", tool: "reflect", args: { entity: "room-1", text: "one" } });
    const second = proposal({ id: "b", tool: "reflect", args: { entity: "room-1", text: "two" } });
    expect(v.validate(first, 1000).status).toBe("pending");
    const m2 = v.validate(second, 2000);
    expect(m2.status).toBe("rejected");
    expect(m2.rejectReason).toMatch(/conflicting/);
  });

  it("allows a non-sensitive tool without a signature", () => {
    const v = new WorldValidator();
    const m = v.validate(proposal({ tool: "reflect", args: {} }), 1000);
    expect(SENSITIVE_TOOLS.has("reflect")).toBe(false);
    expect(m.status).toBe("pending");
  });
});
