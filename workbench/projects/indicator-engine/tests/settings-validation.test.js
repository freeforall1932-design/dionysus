import test from "node:test";
import assert from "node:assert/strict";

import { normalizeSettings } from "../ui/src/settings.js";
import { INDICATORS } from "../ui/src/indicators.js";

test("saved study settings are bounded and invalid values use defaults", () => {
  const settings = normalizeSettings(INDICATORS.ema, {
    length: 0,
    ignored: "<img src=x onerror=alert(1)>",
  });
  assert.deepEqual(settings, { length: 1 });
  assert.deepEqual(normalizeSettings(INDICATORS.ema, { length: "NaN" }), { length: 20 });
  assert.deepEqual(normalizeSettings(INDICATORS.ema, { length: Infinity }), { length: 20 });
  assert.deepEqual(normalizeSettings(INDICATORS.ema, { length: 10000 }), { length: 400 });
  assert.deepEqual(normalizeSettings(INDICATORS.ema, { length: 2.6 }), { length: 3 });
});

test("multipliers and enum settings cannot escape their schemas", () => {
  assert.deepEqual(normalizeSettings(INDICATORS.bb, { length: 20, mult: -100 }), { length: 20, mult: 0.1 });
  assert.deepEqual(normalizeSettings(INDICATORS.bb, { length: 20, mult: Number.NaN }), { length: 20, mult: 2 });
  assert.deepEqual(normalizeSettings(INDICATORS.vwap, { source: "javascript:alert(1)" }), { source: "hlc3" });
  assert.deepEqual(normalizeSettings(INDICATORS.vwap, { source: "hlcc4" }), { source: "hlcc4" });
});

test("non-object saved settings fall back to every default", () => {
  assert.deepEqual(normalizeSettings(INDICATORS.stoch, null), { length: 14, smoothK: 1, smoothD: 3 });
  assert.deepEqual(normalizeSettings(INDICATORS.stoch, []), { length: 14, smoothK: 1, smoothD: 3 });
});
