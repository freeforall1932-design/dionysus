/** Offline Abydos miniature trace. No keys, network, or live model required. */

import { pathToFileURL } from "node:url";
import { MockProvider } from "../provider/adapter.ts";
import type { ActionProposal } from "../types.ts";
import {
  ABYDOS_START,
  abydosMessage,
  createAbydosMiniature,
  type TurnResult,
} from "./miniature.ts";

async function main(): Promise<void> {
  const provider = new MockProvider("abydos-mock", {
    content: "Mock reply: I’ll help.",
  });
  const world = createAbydosMiniature({ provider, sleep: async () => {} });
  const events: TurnResult[] = [];

  // Routine background chatter stays deterministic.
  events.push(await world.turn(abydosMessage({
    id: "routine",
    recipientId: "biscuit",
    direct: false,
    text: "routine plaza gossip",
  })));

  // A direct player address engages the busy dog merchant.
  world.clock.triggerInteraction();
  events.push(await world.turn(abydosMessage({
    id: "direct",
    recipientId: "biscuit",
    direct: true,
    sender: "ari",
    text: "Biscuit, do you have water?",
    simTime: world.clock.snapshot().simTime,
  })));
  world.advance(1_000);
  world.clock.endTurn();

  // An urgent active-cast event is queued for a model turn.
  events.push(await world.turn(abydosMessage({
    id: "urgent",
    recipientId: "dr-sato",
    sender: "kael",
    direct: false,
    text: "help, fire at the clinic",
    simTime: world.clock.snapshot().simTime,
  })));

  const beforeWake = world.nextWake();
  world.advance(120_000);
  const afterWake = world.nextWake();

  const proposal: ActionProposal = {
    id: "mutation-1",
    characterId: "kael",
    tool: "send_message",
    args: { entity: "plaza", text: "Meet at the clinic." },
    simTime: ABYDOS_START,
  };
  const pending = world.propose(proposal, true);
  const mutation = pending.status === "pending" ? world.commit(pending.id) : pending;

  console.log(JSON.stringify({
    fixture: "Abydos miniature — original fictional cast, offline mock provider",
    regions: world.regions,
    characters: world.characters,
    events: events.map((event) => ({
      id: event.message.id,
      recipient: event.recipient.id,
      attention: event.attention.action,
      schedulerUseLlm: event.schedulerUseLlm,
      useLlm: event.useLlm,
      providerCalled: event.providerCalled,
      completion: event.completion?.content ?? null,
    })),
    wake: { before: beforeWake, after: afterWake },
    mutation: { id: mutation.id, status: mutation.status, reason: mutation.rejectReason ?? null },
    providerRequests: provider.recordedRequests().length,
    auditEntries: world.auditLog().length,
  }, null, 2));
}

const isMain = process.argv[1] !== undefined &&
  import.meta.url === pathToFileURL(process.argv[1]).href;
if (isMain) {
  main().catch((error: unknown) => {
    console.error(error instanceof Error ? error.message : String(error));
    process.exitCode = 1;
  });
}
