import { createHash } from "node:crypto";
import { describe, it, expect } from "vitest";
import { WorldValidator, canonicalProposal, defaultSigner, SENSITIVE_TOOLS } from "../src/world/validation.ts";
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
    const good: ActionProposal = { ...p, signature: signer(canonicalProposal(p)) };
    const m = v.validate(good, 1000);
    expect(m.status).toBe("pending");
    const committed = v.commit("p1", 1100);
    expect(committed.status).toBe("applied");
    expect(committed.appliedAt).toBe(1100);
    expect(v.auditLog().length).toBe(1);
  });

  it("signs the same args regardless of key order", () => {
    const signer = defaultSigner("secret");
    const a = proposal({ args: { entity: "room-1", text: "hi" } });
    const b = proposal({ args: { text: "hi", entity: "room-1" } });
    expect(canonicalProposal(a)).toBe(canonicalProposal(b));
    expect(signer(canonicalProposal(a))).toBe(signer(canonicalProposal(b)));
  });

  it("rejects a duplicate mutation id", () => {
    const v = new WorldValidator();
    const p = proposal({ tool: "reflect", args: {} });
    expect(v.validate(p, 1000).status).toBe("pending");
    const dup = v.validate(p, 1001);
    expect(dup.status).toBe("rejected");
    expect(dup.rejectReason).toMatch(/duplicate/);
  });

  it("chains audit hashes so reordering is detectable", () => {
    const v = new WorldValidator();
    v.validate(proposal({ id: "a", tool: "reflect", args: { entity: "r1" } }), 1000);
    v.validate(proposal({ id: "b", tool: "reflect", args: { entity: "r2" } }), 1000);
    v.commit("a", 1100);
    v.commit("b", 1100);
    const log = v.auditLog();
    expect(log.length).toBe(2);
    // Second line's hash must commit to the first line's hash (recompute).
    const [h1, body1] = log[0]!.split(" ");
    const [h2, body2] = log[1]!.split(" ");
    expect(createHash("sha256").update(`${h1}:${body2}`).digest("hex")).toBe(h2);
    // And the first line commits to GENESIS.
    expect(createHash("sha256").update(`GENESIS:${body1}`).digest("hex")).toBe(h1);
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
