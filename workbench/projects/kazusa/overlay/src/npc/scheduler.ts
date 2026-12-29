/**
 * Deterministic background-NPC scheduler.
 *
 * Kazusa writes durable activity leases (start_task/delay_task) and keeps one
 * simulation-time timer for the soonest lease end via createWakeSchedule. We
 * mirror that with a tiny lease model: background NPCs follow deterministic
 * schedules and only become LLM-driven when directly engaged (a player address
 * or direct message). This keeps routine life cheap — no model call per event.
 */

import type { CharacterConfig, ChatMessage, SimTime } from "../types.ts";

export interface ActivityLease {
  readonly characterId: string;
  readonly type: string; // e.g. "sleeping", "eating", "studying", "traveling"
  readonly startAt: SimTime;
  readonly endAt: SimTime;
  readonly description: string;
}

export class NpcScheduler {
  private readonly leases = new Map<string, ActivityLease>();

  /** Arms a deterministic activity lease for a character. */
  start(lease: ActivityLease): void {
    this.leases.set(lease.characterId, lease);
  }

  clear(characterId: string): void {
    this.leases.delete(characterId);
  }

  /** Is the character mid-activity at `simTime`? */
  isActive(characterId: string, simTime: SimTime): boolean {
    const lease = this.leases.get(characterId);
    if (!lease) return false;
    return simTime >= lease.startAt && simTime < lease.endAt;
  }

  activeLease(characterId: string): ActivityLease | undefined {
    return this.leases.get(characterId);
  }

  /**
   * The soonest lease-end across all characters — Kazusa's single wake timer.
   * Returns null when nothing is scheduled.
   */
  nextWake(simTime: SimTime): SimTime | null {
    let soonest: SimTime | null = null;
    for (const lease of this.leases.values()) {
      if (lease.endAt > simTime && (soonest === null || lease.endAt < soonest)) {
        soonest = lease.endAt;
      }
    }
    return soonest;
  }

  /**
   * Cheap policy: should this character spend an LLM brain turn on `message`?
   * Background NPCs stay deterministic unless the message is a direct player
   * address. (Kazusa's answerPlayersFirst + categorical attention decision.)
   */
  shouldUseLlm(character: CharacterConfig, message: ChatMessage): boolean {
    if (message.direct) return true;
    if (!character.background) return true; // active cast may always think
    // Background NPC, routine overheard line: stay deterministic.
    return false;
  }
}
