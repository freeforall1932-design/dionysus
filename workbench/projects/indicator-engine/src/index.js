// indicator-engine — public surface.
//
// CP-0: no indicator is implemented yet. This module exists so that the shape the
// rest of the project codes against is fixed *before* the first implementation:
//   - a Bar is a plain object { t, o, h, l, c, v }
//   - every indicator is a pure function (bars, settings) => Series
//   - a Series is aligned 1:1 with `bars`; warm-up is null, never 0, never skipped
//   - nothing reads the clock, the network, or the filesystem
//
// See ../PLAN.md for the checkpoint that fills each of these in.

/** @typedef {{ t: number, o: number, h: number, l: number, c: number, v?: number }} Bar */

/**
 * Every indicator module default-exports this shape.
 * @typedef {Object} Indicator
 * @property {string} id           matches specs/<id>.md
 * @property {string} displayName
 * @property {Record<string, unknown>} defaults
 * @property {string[]} outputIds  series names in the returned Series
 * @property {(bars: Bar[], settings?: Record<string, unknown>) => Record<string, (number|null)[]>} compute
 */

/** Thrown by every invalid-input path; never swallowed. */
export class InputError extends Error {
  constructor(message) {
    super(message);
    this.name = "InputError";
  }
}

/**
 * The single validation gate every indicator goes through. Keeping it here (not in
 * each indicator) is what makes "reject bad series" a contract rather than a habit.
 * @param {Bar[]} bars
 * @returns {Bar[]}
 */
export function assertBars(bars) {
  if (!Array.isArray(bars)) throw new InputError("bars must be an array");
  let lastT = -Infinity;
  for (let i = 0; i < bars.length; i += 1) {
    const b = bars[i];
    if (b === null || typeof b !== "object") throw new InputError(`bar ${i} is not an object`);
    for (const k of ["t", "o", "h", "l", "c"]) {
      if (typeof b[k] !== "number" || !Number.isFinite(b[k])) {
        throw new InputError(`bar ${i}: ${k} must be a finite number`);
      }
    }
    if (b.t <= lastT) throw new InputError(`bar ${i}: timestamps must strictly increase`);
    if (b.h < b.l) throw new InputError(`bar ${i}: high < low`);
    lastT = b.t;
  }
  return bars;
}

/** A series that is all nulls and has the right length — used by unimplemented stubs. */
export function emptySeries(length, outputs) {
  return Object.fromEntries(outputs.map((id) => [id, new Array(length).fill(null)]));
}

/** The Tier-1/Tier-2 scope, in the order they will be built. */
export const ROADMAP = Object.freeze([
  { id: "sma", tier: 1 },
  { id: "ema", tier: 1 },
  { id: "rsi", tier: 1 },
  { id: "macd", tier: 1 },
  { id: "bb", tier: 1 },
  { id: "atr", tier: 1 },
  { id: "vwap", tier: 1 },
  { id: "stoch", tier: 2 },
  { id: "adx", tier: 2 },
  { id: "supertrend", tier: 2 },
  { id: "ichimoku", tier: 2 },
]);

// --- session / interval layer (CP-5, E-6) ---------------------------------
// Re-exported here so a consumer has one import for the package surface rather
// than reaching into files. bars.js imports InputError back from this module;
// ESM live bindings make that safe in both import orders (t || b), which
// tests/bars.test.js asserts.
export * from "./bars.js";
