// api.test.js — the engine's input contract (CP-0).
// assertBars is the single gate every indicator will use; if it lets a bad series
// through, every later test is measuring garbage.

import test from "node:test";
import assert from "node:assert/strict";
import { assertBars, emptySeries, InputError, ROADMAP } from "../src/index.js";

const bar = (t, o = 10, h = 11, l = 9, c = 10.5) => ({ t, o, h, l, c });

test("accepts a well-formed series", () => {
  const bars = [bar(0), bar(60_000)];
  assert.equal(assertBars(bars), bars);
});

const bad = {
  "not an array": null,
  "a non-object bar": [null],
  "a non-finite price": [{ t: 0, o: 1, h: 2, l: 1, c: Number.NaN }],
  "a missing field": [{ t: 0, o: 1, h: 2, l: 1 }],
  "a duplicate timestamp": [bar(0), bar(0)],
  "out-of-order timestamps": [bar(60_000), bar(0)],
  "high below low": [bar(0, 10, 9, 11, 10)],
};

for (const [name, bars] of Object.entries(bad)) {
  test(`rejects ${name}`, () => {
    assert.throws(() => assertBars(bars), InputError);
  });
}

test("emptySeries is all nulls and the right length", () => {
  const s = emptySeries(4, ["a", "b"]);
  assert.deepEqual(Object.keys(s), ["a", "b"]);
  assert.deepEqual(s.a, [null, null, null, null]);
});

test("roadmap is Tier 1 then Tier 2, with unique ids", () => {
  const ids = ROADMAP.map((r) => r.id);
  assert.equal(new Set(ids).size, ids.length, "duplicate id in roadmap");
  assert.equal(ROADMAP.filter((r) => r.tier === 1).length, 7);
  assert.deepEqual(
    ROADMAP.filter((r) => r.tier === 1).map((r) => r.id),
    ["sma", "ema", "rsi", "macd", "bb", "atr", "vwap"],
  );
});
