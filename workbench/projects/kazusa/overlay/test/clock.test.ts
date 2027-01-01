import { describe, it, expect } from "vitest";
import { ClockDilation } from "../src/clock/dilation.ts";

describe("ClockDilation", () => {
  it("dilates to 0.4x on interaction and restores on endTurn", () => {
    const c = new ClockDilation({ initialSpeed: 1 });
    c.triggerInteraction();
    expect(c.snapshot().speed).toBeCloseTo(0.4);
    c.endTurn();
    expect(c.snapshot().speed).toBe(1);
  });

  it("restores to the outermost speed across nested interactions", () => {
    const c = new ClockDilation({ initialSpeed: 2 });
    c.triggerInteraction(); // -> 0.4, stacked prev=2
    c.triggerInteraction(); // -> 0.4, stacked prev=0.4
    expect(c.snapshot().speed).toBeCloseTo(0.4);
    c.endTurn();
    expect(c.snapshot().speed).toBeCloseTo(0.4); // inner restores to outer's 0.4
    c.endTurn();
    expect(c.snapshot().speed).toBe(2);
  });

  it("rejects endTurn without an active interaction", () => {
    const c = new ClockDilation();
    expect(() => c.endTurn()).toThrow();
  });

  it("rejects a negative initialSpeed (constructor validates like setSpeed)", () => {
    expect(() => new ClockDilation({ initialSpeed: -1 })).toThrow(/negative/);
    expect(() => new ClockDilation({ initialSpeed: -0.5 })).toThrow(/negative/);
  });

  it("allows a zero initialSpeed (paused clock)", () => {
    const c = new ClockDilation({ initialSpeed: 0 });
    expect(c.snapshot().speed).toBe(0);
    c.advance(1000);
    expect(c.snapshot().simTime).toBe(0);
  });

  it("admits requests only within the concurrent budget while dilated", () => {
    const c = new ClockDilation({ maxConcurrentRequests: 2 });
    c.triggerInteraction();
    expect(c.beginRequest()).toBe(true);
    expect(c.beginRequest()).toBe(true);
    expect(c.beginRequest()).toBe(false); // budget exhausted -> defer
    c.endRequest();
    expect(c.beginRequest()).toBe(true);
  });

  it("advances simulated time at the current speed", () => {
    const c = new ClockDilation({ initialSpeed: 1, initialSimTime: 0 });
    c.triggerInteraction();
    c.advance(1000); // 1000 real ms * 0.4
    expect(c.snapshot().simTime).toBeCloseTo(400);
  });
});
