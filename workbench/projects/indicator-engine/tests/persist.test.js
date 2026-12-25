// persist.test.js — the store must never wedge the chart.
// We stub a minimal localStorage, because node has no DOM.

import test from "node:test";
import assert from "node:assert/strict";

const store = new Map();
globalThis.localStorage = {
  getItem: (k) => (store.has(k) ? store.get(k) : null),
  setItem: (k, v) => store.set(k, String(v)),
  removeItem: (k) => store.delete(k),
};

const { loadState, saveState, savePreset, loadPreset, deletePreset, listPresets, exportStudies, importStudies, clearState } =
  await import("../ui/src/persist.js");

test("a missing store yields an empty, well-formed state", () => {
  clearState();
  const s = loadState();
  assert.deepEqual(s.studies, []);
  assert.equal(s.last, null);
  assert.deepEqual(s.presets, {});
});

test("save then load round-trips studies and the view", () => {
  clearState();
  assert.ok(saveState({ symbol: "ETHUSDT", interval: "4h", studies: [{ id: "ema", settings: { length: 55 } }] }));
  const s = loadState();
  assert.equal(s.last.symbol, "ETHUSDT");
  assert.equal(s.last.interval, "4h");
  assert.deepEqual(s.studies, [{ id: "ema", settings: { length: 55 } }]);
});

test("a corrupt store is discarded, not thrown", () => {
  localStorage.setItem("indicator-engine.v1", "{not json");
  assert.deepEqual(loadState().studies, []);
  localStorage.setItem("indicator-engine.v1", JSON.stringify({ version: 99, studies: "nope" }));
  assert.deepEqual(loadState().studies, []);
});

test("studies with no id or settings are filtered out on load", () => {
  localStorage.setItem("indicator-engine.v1", JSON.stringify({
    version: 1, last: null, presets: {},
    studies: [{ id: "ema", settings: {} }, { settings: {} }, { id: 42, settings: {} }, null],
  }));
  assert.deepEqual(loadState().studies, [{ id: "ema", settings: {} }]);
});

test("presets save, list, load and delete", () => {
  clearState();
  assert.ok(savePreset("scalp", [{ id: "ema", settings: { length: 9 } }]));
  assert.deepEqual(listPresets(), ["scalp"]);
  assert.deepEqual(loadPreset("scalp"), [{ id: "ema", settings: { length: 9 } }]);
  assert.equal(loadPreset("nope"), null);
  assert.ok(deletePreset("scalp"));
  assert.deepEqual(listPresets(), []);
});

test("blank preset names are refused", () => {
  clearState();
  assert.equal(savePreset("   ", []), false);
});

test("export/import is lossless and rejects junk", () => {
  const studies = [{ id: "rsi", settings: { length: 21 } }];
  const text = exportStudies(studies);
  assert.deepEqual(importStudies(text), studies);
  assert.equal(importStudies("{oops"), null);
  assert.equal(importStudies('{"nope":1}'), null);
});

test("import drops entries that are not studies", () => {
  const text = JSON.stringify({ version: 1, studies: [{ id: "ema", settings: {} }, { id: null }] });
  assert.deepEqual(importStudies(text), [{ id: "ema", settings: {} }]);
});

test("malformed persisted presets are discarded instead of reaching the UI", () => {
  localStorage.setItem("indicator-engine.v1", JSON.stringify({
    version: 1, last: "not-an-object",
    studies: [{ id: "ema", settings: [] }, null],
    presets: { bad: "not-an-array", alsoBad: [null, { id: 4 }], good: [{ id: "rsi", settings: { length: 21 } }] },
  }));
  const state = loadState();
  assert.equal(state.last, null);
  assert.deepEqual(state.studies, []);
  assert.deepEqual(state.presets, { alsoBad: [], good: [{ id: "rsi", settings: { length: 21 } }] });
  assert.deepEqual(loadPreset("good"), [{ id: "rsi", settings: { length: 21 } }]);
  assert.deepEqual(loadPreset("alsoBad"), []);
  assert.equal(loadPreset("bad"), null);
});

test("preset names cannot mutate the preset dictionary prototype", () => {
  clearState();
  assert.ok(savePreset("__proto__", [{ id: "ema", settings: { length: 8 } }]));
  assert.deepEqual(listPresets(), ["__proto__"]);
  assert.deepEqual(loadPreset("__proto__"), [{ id: "ema", settings: { length: 8 } }]);
  assert.equal({}.length, undefined);
});
