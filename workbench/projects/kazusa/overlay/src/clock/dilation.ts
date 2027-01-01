/**
 * Interaction-triggered clock dilation overlay.
 *
 * Kazusa's Clock.setSpeed exists, but the automatic "slow to 0.4x when an
 * interaction begins, restore when the turn ends, with a max concurrent-request
 * budget" is a reviewed overlay (research 2026-12-24). This implements it:
 *   - triggerInteraction() pushes speed 0.4 and opens a request budget;
 *   - endTurn() pops back to the previous speed (nested interactions safe);
 *   - requestBudget guards new requests while dilated so a burst cannot blow
 *     provider RPM/TPM even though sim-time is slowed.
 *
 * Important: dilation slows SIMULATED time only; it does not cap provider
 * requests per real minute. The request budget is what protects quota.
 */

import type { ClockSnapshot, SimTime } from "../types.ts";

const DILATION_SPEED = 0.4;

export class ClockDilation {
  private speed = 1;
  private readonly holds: number[] = []; // stacked pre-dilation speeds
  private activeRequests = 0;
  private readonly maxConcurrentRequests: number;
  private simTime: SimTime;

  constructor(opts: { initialSpeed?: number; maxConcurrentRequests?: number; initialSimTime?: SimTime } = {}) {
    // Route through setSpeed so a negative initialSpeed is rejected the same
    // way a negative setSpeed would be (previously it bypassed validation).
    this.setSpeed(opts.initialSpeed ?? 1);
    this.maxConcurrentRequests = opts.maxConcurrentRequests ?? 6;
    this.simTime = opts.initialSimTime ?? 0;
  }

  snapshot(): ClockSnapshot {
    return {
      simTime: this.simTime,
      speed: this.speed,
      formatted: new Date(this.simTime).toISOString(),
      hold: this.holds.length > 0 ? "interaction" : undefined,
    };
  }

  private setSpeed(speed: number): void {
    if (speed < 0) throw new Error(`speed cannot be negative: ${speed}`);
    this.speed = speed;
  }

  /** Begin an interaction: dilate to 0.4x and open a request budget. */
  triggerInteraction(): void {
    this.holds.push(this.speed);
    this.setSpeed(DILATION_SPEED);
  }

  /** End the current interaction turn and restore the previous speed. */
  endTurn(): void {
    const prev = this.holds.pop();
    if (prev === undefined) {
      throw new Error("endTurn() called with no active interaction");
    }
    this.setSpeed(prev);
  }

  /** Whether a new provider request may be admitted while dilated. */
  canAcceptRequest(): boolean {
    if (this.holds.length === 0) return true;
    return this.activeRequests < this.maxConcurrentRequests;
  }

  /** Admit a request if budget allows; returns false (defer) otherwise. */
  beginRequest(): boolean {
    if (!this.canAcceptRequest()) return false;
    this.activeRequests += 1;
    return true;
  }

  endRequest(): void {
    if (this.activeRequests > 0) this.activeRequests -= 1;
  }

  /** Advance simulated time (used by the world loop; speed applies). */
  advance(realMs: number): void {
    this.simTime += realMs * this.speed;
  }

  isDilated(): boolean {
    return this.holds.length > 0;
  }
}
