/**
 * Dionysus-side Kazusa overlay — public surface.
 *
 * Phase 2 scaffold: self-contained, hermetic, no network or keys required to
 * build or test. Mirrors pinned Kazusa constants and the research's recommended
 * local-first architecture (one authoritative world, small active cast,
 * deterministic background NPCs, bounded context, signed interaction approval).
 */

export * from "./types.ts";
export * from "./provider/adapter.ts";
export * from "./provider/google.ts";
export * from "./provider/router.ts";
export * from "./npc/scheduler.ts";
export * from "./attention/policy.ts";
export * from "./clock/dilation.ts";
export * from "./context/budget.ts";
export * from "./world/validation.ts";
export * from "./benchmark/scenarios.ts";
export * from "./benchmark/score.ts";
export * from "./benchmark/harness.ts";
export * from "./simulation/miniature.ts";
