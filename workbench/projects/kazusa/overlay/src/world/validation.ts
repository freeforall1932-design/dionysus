/**
 * World-state authority: validate, order, and audit action proposals.
 *
 * Model output PROPOSES; the world process VALIDATES and commits. This mirrors
 * Kazusa's central clock + transaction model and adds the research's
 * "interaction approval / signed audit" requirement for sensitive mutations.
 *
 * Rules enforced here:
 *   - A proposal must carry a signature when the tool is sensitive.
 *   - Two pending mutations that would touch the same entity are conflicting:
 *     the second is rejected (no duplicate world mutation). This is exactly the
 *     hazard the "never replay a partial tool call on another credential" rule
 *     guards against, enforced server-side.
 *   - Every applied mutation is appended to a tamper-evident audit log.
 */

import { createHash, createHmac } from "node:crypto";
import type {
  ActionProposal,
  SimTime,
  WorldMutation,
} from "../types.ts";

export const SENSITIVE_TOOLS = new Set(["send_message", "speak", "create_group", "transfer", "admin"]);

export type Signer = (canonical: string) => string;

export function defaultSigner(secret: string): Signer {
  // HMAC-SHA256 (not a plain hash of secret||message, which is
  // length-extension vulnerable).
  return (canonical) => createHmac("sha256", secret).update(canonical).digest("hex");
}

/** Stable JSON with sorted object keys (recursive), so key order never matters. */
export function stableStringify(value: unknown): string {
  if (value === null || typeof value !== "object") return JSON.stringify(value) ?? "null";
  if (Array.isArray(value)) return `[${value.map(stableStringify).join(",")}]`;
  const obj = value as Record<string, unknown>;
  const keys = Object.keys(obj).sort();
  return `{${keys.map((k) => `${JSON.stringify(k)}:${stableStringify(obj[k])}`).join(",")}}`;
}

/** Canonical serialization used for signing (exported for tests/callers). */
export function canonicalProposal(p: ActionProposal): string {
  return stableStringify({
    characterId: p.characterId,
    tool: p.tool,
    args: p.args,
    simTime: p.simTime,
  });
}

export class WorldValidator {
  private readonly applied: WorldMutation[] = [];
  private readonly pending = new Map<string, WorldMutation>();
  private readonly audit: string[] = [];
  private lastHash = "GENESIS";

  constructor(
    private readonly opts: {
      readonly signer?: Signer;
      readonly conflictWindowMs?: number;
    } = {},
  ) {}

  /** Canonical, stable serialization of a proposal for signing/conflict keys. */
  private canonical(p: ActionProposal): string {
    return canonicalProposal(p);
  }

  /** Rejects when a sensitive tool lacks a signature or the signature is wrong. */
  private checkSignature(p: ActionProposal): string | null {
    if (!SENSITIVE_TOOLS.has(p.tool)) return null;
    if (!p.signature) return "sensitive tool requires a signature";
    const signer = this.opts.signer;
    if (!signer) return null; // no signer configured: signature presence only
    const expected = signer(this.canonical(p));
    if (expected !== p.signature) return "signature mismatch";
    return null;
  }

  /** Two pending mutations touching the same entity+tool conflict within the window. */
  private conflictKey(p: ActionProposal): string {
    const target = (p.args.entity as string) ?? p.characterId;
    return `${target}:${p.tool}`;
  }

  validate(p: ActionProposal, simTime: SimTime): WorldMutation {
    if (this.pending.has(p.id)) {
      return this.reject(p, "duplicate mutation id");
    }
    const sigErr = this.checkSignature(p);
    if (sigErr) {
      return this.reject(p, sigErr);
    }
    const window = this.opts.conflictWindowMs ?? Number.POSITIVE_INFINITY;
    const key = this.conflictKey(p);
    for (const pend of this.pending.values()) {
      if (this.conflictKey(pend) === key && Math.abs(pend.simTime - simTime) <= window) {
        return this.reject(p, "conflicting pending mutation for same entity/tool");
      }
    }
    const mutation: WorldMutation = { ...p, status: "pending" };
    this.pending.set(p.id, mutation);
    return mutation;
  }

  private reject(p: ActionProposal, reason: string): WorldMutation {
    const m: WorldMutation = { ...p, status: "rejected", rejectReason: reason };
    this.audit.push(this.auditLine(m));
    return m;
  }

  /** Commit a previously-validated pending mutation. */
  commit(id: string, simTime: SimTime): WorldMutation {
    const m = this.pending.get(id);
    if (!m) {
      const rejected: WorldMutation = {
        id,
        characterId: "",
        tool: "",
        args: {},
        simTime,
        status: "rejected",
        rejectReason: "unknown mutation id",
      };
      this.audit.push(this.auditLine(rejected));
      return rejected;
    }
    const committed: WorldMutation = { ...m, status: "applied", appliedAt: simTime };
    this.pending.delete(id);
    this.applied.push(committed);
    this.audit.push(this.auditLine(committed));
    return committed;
  }

  private auditLine(m: WorldMutation): string {
    // Hash-chained: each line commits to the previous hash, so deletion or
    // reordering is detectable (independent hashes are not).
    const body = `${m.id}|${m.characterId}|${m.tool}|${m.status}|${m.appliedAt ?? m.simTime}`;
    const hash = createHash("sha256").update(`${this.lastHash}:${body}`).digest("hex");
    this.lastHash = hash;
    return `${hash} ${body}`;
  }

  auditLog(): readonly string[] {
    return [...this.audit];
  }

  pendingCount(): number {
    return this.pending.size;
  }

  appliedCount(): number {
    return this.applied.length;
  }
}
