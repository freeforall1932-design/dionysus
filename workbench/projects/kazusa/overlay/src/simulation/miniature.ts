/**
 * A compact, deterministic world for offline integration tests.
 *
 * The Abydos data below is an original fictional fixture, not canonical Abydos
 * cast data. It deliberately has three nearby regions, three cast members and
 * four sparse background NPCs. The harness composes the overlay's real clock,
 * scheduler, attention, context, provider and world-validation modules; it does
 * not reimplement those policies or make network calls.
 */

import { AttentionPolicy } from "../attention/policy.ts";
import { ClockDilation } from "../clock/dilation.ts";
import { assembleContext, type AssembleResult } from "../context/budget.ts";
import {
  MockProvider,
  withRetryAfter,
  type ProviderAdapter,
} from "../provider/adapter.ts";
import { NpcScheduler, type ActivityLease } from "../npc/scheduler.ts";
import {
  SENSITIVE_TOOLS,
  WorldValidator,
  canonicalProposal,
  defaultSigner,
  type Signer,
} from "../world/validation.ts";
import type {
  ActionProposal,
  AttentionDecision,
  CharacterConfig,
  ChatCompletion,
  ChatMessage,
  ChatMessageRole,
  SimTime,
  WorldMutation,
} from "../types.ts";

export interface MiniRegion {
  readonly id: string;
  readonly name: string;
  readonly description: string;
  /** Metres on a local map, relative to the plaza origin. */
  readonly x: number;
  readonly y: number;
}

export type MiniNpcKind =
  | "robot-villain"
  | "thug"
  | "dog-merchant"
  | "businessman";

export interface MiniCharacter extends CharacterConfig {
  readonly regionId: string;
  readonly role: string;
  readonly npcKind?: MiniNpcKind;
}

export interface DirectedMessage extends ChatMessage {
  readonly recipientId: string;
}

export interface RouteResult {
  readonly message: DirectedMessage;
  readonly recipient: MiniCharacter;
  readonly busy: boolean;
  readonly attention: AttentionDecision;
  readonly schedulerUseLlm: boolean;
  /** Both existing policies must permit a model turn. */
  readonly useLlm: boolean;
}

export interface TurnResult extends RouteResult {
  readonly providerCalled: boolean;
  readonly completion?: ChatCompletion;
  readonly context?: AssembleResult;
  /** True when the request budget or context policy deferred the turn. */
  readonly deferred?: boolean;
}

export interface MiniatureOptions {
  readonly leases?: readonly ActivityLease[];
  readonly provider?: ProviderAdapter;
  readonly signer?: Signer;
  readonly initialSimTime?: SimTime;
  readonly contextCap?: number;
  readonly maxConcurrentRequests?: number;
  readonly conflictWindowMs?: number;
  readonly sleep?: (ms: number) => Promise<void>;
}

/**
 * Compose the overlay policies into a small world loop.
 *
 * A model turn requires both the scheduler's permission and an attention action
 * of STEER or QUEUE_NEXT. Thus routine background chatter stays deterministic,
 * while direct address and urgent active-cast events can use a provider.
 */
export class MiniatureWorld {
  readonly scheduler = new NpcScheduler();
  readonly attention = new AttentionPolicy();
  readonly clock: ClockDilation;
  readonly provider: ProviderAdapter;
  readonly validator: WorldValidator;

  private readonly histories = new Map<string, ChatMessageRole[]>();
  private readonly contextCap: number;
  private readonly sleep: (ms: number) => Promise<void>;
  private readonly signer: Signer;

  constructor(
    readonly regions: readonly MiniRegion[],
    readonly characters: readonly MiniCharacter[],
    opts: MiniatureOptions = {},
  ) {
    this.clock = new ClockDilation({
      initialSimTime: opts.initialSimTime ?? 0,
      maxConcurrentRequests: opts.maxConcurrentRequests,
    });
    this.provider = opts.provider ?? new MockProvider("miniature-mock");
    this.signer = opts.signer ?? defaultSigner("miniature-test-secret");
    this.validator = new WorldValidator({
      signer: this.signer,
      conflictWindowMs: opts.conflictWindowMs,
    });
    this.contextCap = opts.contextCap ?? 512;
    this.sleep = opts.sleep ?? ((ms) => new Promise((resolve) => setTimeout(resolve, ms)));
    for (const lease of opts.leases ?? []) this.scheduler.start(lease);
  }

  region(id: string): MiniRegion {
    const region = this.regions.find((r) => r.id === id);
    if (!region) throw new Error(`unknown region: ${id}`);
    return region;
  }

  character(id: string): MiniCharacter {
    const character = this.characters.find((c) => c.id === id);
    if (!character) throw new Error(`unknown character: ${id}`);
    return character;
  }

  /** Other regions within `radiusM` metres of the supplied region. */
  nearbyRegions(regionId: string, radiusM = 150): readonly MiniRegion[] {
    const origin = this.region(regionId);
    return this.regions.filter((region) => {
      if (region.id === regionId) return false;
      return Math.hypot(region.x - origin.x, region.y - origin.y) <= radiusM;
    });
  }

  charactersInRegion(regionId: string): readonly MiniCharacter[] {
    this.region(regionId);
    return this.characters.filter((character) => character.regionId === regionId);
  }

  /** Route one message without performing I/O. */
  route(message: DirectedMessage): RouteResult {
    const recipient = this.character(message.recipientId);
    const simTime = this.clock.snapshot().simTime;
    const busy = this.scheduler.isActive(recipient.id, simTime);
    const attention = this.attention.decide(message, { busy, simTime });
    const schedulerUseLlm = this.scheduler.shouldUseLlm(recipient, message);
    const useLlm = schedulerUseLlm &&
      (attention.action === "STEER" || attention.action === "QUEUE_NEXT");
    return { message, recipient, busy, attention, schedulerUseLlm, useLlm };
  }

  private persona(character: MiniCharacter): string {
    const region = this.region(character.regionId);
    return `You are ${character.name}, ${character.role} in ${region.name}. Stay in character and reply briefly.`;
  }

  /** Route and, when permitted, perform one mocked or injected provider turn. */
  async turn(message: DirectedMessage): Promise<TurnResult> {
    const route = this.route(message);
    if (!route.useLlm) return { ...route, providerCalled: false };
    if (!this.clock.beginRequest()) {
      return { ...route, providerCalled: false, deferred: true };
    }

    try {
      const incoming: ChatMessageRole = { role: "user", content: message.text };
      const history = this.histories.get(route.recipient.id) ?? [];
      const context = assembleContext(
        this.persona(route.recipient),
        [...history, incoming],
        { cap: this.contextCap },
      );
      if (context.infeasible) {
        return { ...route, providerCalled: false, deferred: true, context };
      }

      const completion = await withRetryAfter(
        () => this.provider.chat({
          model: route.recipient.model ?? "mock",
          messages: context.messages,
          maxTokens: 128,
          temperature: 0.2,
        }),
        { sleep: this.sleep },
      );
      const nextHistory: ChatMessageRole[] = [
        ...context.messages.slice(1),
        { role: "assistant", content: completion.content },
      ];
      this.histories.set(route.recipient.id, nextHistory);
      return { ...route, providerCalled: true, completion, context };
    } finally {
      this.clock.endRequest();
    }
  }

  advance(realMs: number): void {
    this.clock.advance(realMs);
  }

  nextWake(): SimTime | null {
    return this.scheduler.nextWake(this.clock.snapshot().simTime);
  }

  /** Validate a proposal; `sign` opts into signing sensitive fixture actions. */
  propose(proposal: ActionProposal, sign = false): WorldMutation {
    const candidate = sign && SENSITIVE_TOOLS.has(proposal.tool) && !proposal.signature
      ? { ...proposal, signature: this.signer(canonicalProposal(proposal)) }
      : proposal;
    return this.validator.validate(candidate, this.clock.snapshot().simTime);
  }

  commit(id: string): WorldMutation {
    return this.validator.commit(id, this.clock.snapshot().simTime);
  }

  auditLog(): readonly string[] {
    return this.validator.auditLog();
  }
}

export const ABYDOS_START = Date.UTC(2027, 0, 1, 12, 0, 0);

/** Three regions within roughly 150 metres of one another. */
export const ABYDOS_REGIONS: readonly MiniRegion[] = [
  {
    id: "plaza",
    name: "Abydos Plaza",
    description: "Market square and clinic steps",
    x: 0,
    y: 0,
  },
  {
    id: "clinic",
    name: "Abydos Clinic",
    description: "Small clinic beside the plaza",
    x: 80,
    y: 40,
  },
  {
    id: "workshop",
    name: "Abydos Workshop",
    description: "Repair workshop behind the plaza",
    x: -60,
    y: 70,
  },
];

/** Three cast members plus four deliberately sparse background NPCs. */
export const ABYDOS_CHARACTERS: readonly MiniCharacter[] = [
  { id: "ari", name: "Ari", role: "player", regionId: "plaza", isPlayer: true, background: false },
  { id: "kael", name: "Kael", role: "active cast", regionId: "plaza", background: false, model: "mock" },
  { id: "dr-sato", name: "Dr. Sato", role: "active cast", regionId: "clinic", background: false, model: "mock" },
  { id: "vex-9", name: "VEX-9", role: "robot villain", regionId: "workshop", background: true, npcKind: "robot-villain" },
  { id: "bolt", name: "Bolt", role: "thug", regionId: "plaza", background: true, npcKind: "thug" },
  { id: "biscuit", name: "Biscuit", role: "dog merchant", regionId: "plaza", background: true, npcKind: "dog-merchant" },
  { id: "ledger", name: "Mr. Ledger", role: "businessman", regionId: "clinic", background: true, npcKind: "businessman" },
];

/** Routine leases make the small world active without creating NPC chatter. */
export const ABYDOS_LEASES: readonly ActivityLease[] = [
  {
    characterId: "biscuit",
    type: "selling",
    startAt: ABYDOS_START,
    endAt: ABYDOS_START + 300_000,
    description: "selling dog treats at the plaza",
  },
  {
    characterId: "bolt",
    type: "patrolling",
    startAt: ABYDOS_START,
    endAt: ABYDOS_START + 120_000,
    description: "patrolling the plaza",
  },
  {
    characterId: "vex-9",
    type: "guarding",
    startAt: ABYDOS_START,
    endAt: ABYDOS_START + 600_000,
    description: "guarding the workshop",
  },
  {
    characterId: "ledger",
    type: "working",
    startAt: ABYDOS_START,
    endAt: ABYDOS_START + 480_000,
    description: "closing the clinic accounts",
  },
];

export interface AbydosOptions extends Omit<MiniatureOptions, "leases" | "initialSimTime"> {}

/** Build the fixture with its regions, cast and routine leases already installed. */
export function createAbydosMiniature(opts: AbydosOptions = {}): MiniatureWorld {
  return new MiniatureWorld(ABYDOS_REGIONS, ABYDOS_CHARACTERS, {
    ...opts,
    leases: ABYDOS_LEASES,
    initialSimTime: ABYDOS_START,
  });
}

/** Message helper shared by the offline demo and its integration tests. */
export function abydosMessage(over: Partial<DirectedMessage> = {}): DirectedMessage {
  return {
    id: "message-1",
    chatId: "abydos-plaza",
    recipientId: "biscuit",
    direct: false,
    sender: "bolt",
    text: "The gulls stole another sandwich.",
    simTime: ABYDOS_START,
    ...over,
  };
}
