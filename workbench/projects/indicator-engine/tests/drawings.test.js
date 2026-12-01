// drawings.test.js — the geometry that a browser would otherwise be needed to see.
import test from "node:test";
import assert from "node:assert/strict";

const { FIB_LEVELS, fibLevels, measureStats } = await import("../ui/src/drawings.js");

const p = (time, price) => ({ time, price });

test("fib ladder is the conventional one, ascending, with both anchors included", () => {
  assert.deepEqual(FIB_LEVELS, [0, 0.236, 0.382, 0.5, 0.618, 0.786, 1]);
  for (let i = 1; i < FIB_LEVELS.length; i++) assert.ok(FIB_LEVELS[i] > FIB_LEVELS[i - 1]);
});

test("fib levels interpolate between the anchors", () => {
  const levels = fibLevels(p(0, 100), p(10, 200));
  assert.equal(levels[0].price, 100);
  assert.equal(levels.at(-1).price, 200);
  assert.equal(levels.find((l) => l.level === 0.5).price, 150);
  assert.ok(Math.abs(levels.find((l) => l.level === 0.618).price - 161.8) < 1e-9);
});

test("fib levels work downward too — a retracement of a decline", () => {
  const levels = fibLevels(p(0, 200), p(10, 100));
  assert.equal(levels[0].price, 200);
  assert.equal(levels.at(-1).price, 100);
  assert.ok(levels.find((l) => l.level === 0.382).price < 200);
});

test("fib levels tolerate a zero-length anchor pair", () => {
  const levels = fibLevels(p(0, 42), p(0, 42));
  assert.ok(levels.every((l) => l.price === 42));
});

test("measure reports price change, percentage and bar count", () => {
  const m = measureStats(p(0, 100), p(6 * 3600, 110), 3600);
  assert.equal(m.dPrice, 10);
  assert.equal(m.pct, 10);
  assert.equal(m.bars, 6);
  assert.equal(m.up, true);
  assert.equal(m.text, "+10.00 (+10.00%) · 6 bars");
});

test("measure signs a decline and counts bars backwards as negative", () => {
  const m = measureStats(p(6 * 3600, 110), p(0, 100), 3600);
  assert.equal(m.dPrice, -10);
  assert.equal(m.up, false);
  assert.match(m.text, /^-10\.00 \(-9\.09%\) · -6 bars$/);
});

test("measure survives a zero bar spacing instead of dividing by zero", () => {
  const m = measureStats(p(0, 100), p(3600, 101), 0);
  assert.equal(m.bars, 0);
  assert.ok(Number.isFinite(m.pct));
});

test("measure survives a zero start price", () => {
  const m = measureStats(p(0, 0), p(3600, 5), 3600);
  assert.equal(m.pct, 0);
  assert.ok(Number.isFinite(m.pct));
});

test("labels never collide: minimum spacing is enforced top to bottom", async () => {
  const { staggerLabels } = await import("../ui/src/drawings.js");
  const out = staggerLabels([100, 104, 108, 112]);   // 4px apart, needs 12
  assert.equal(out[0], 100);
  assert.ok(out[1] >= out[0] + 12);
  assert.ok(out[2] >= out[1] + 12);
  assert.ok(out[3] >= out[2] + 12);
});

test("labels already clear of each other are left alone", async () => {
  const { staggerLabels } = await import("../ui/src/drawings.js");
  assert.deepEqual(staggerLabels([10, 40, 80]), [10, 40, 80]);
});

test("out-of-order input is ordered by position, not by index", async () => {
  const { staggerLabels } = await import("../ui/src/drawings.js");
  const out = staggerLabels([200, 100, 100]);
  assert.equal(out.length, 3);
  assert.equal(out[0], 200, "the lowest index keeps its own position when it clears the others");
  assert.equal(out[1], 100);
  assert.equal(out[2], 112, "the duplicate is pushed clear of the one above it");
  const sorted = [...out].sort((a, b) => a - b);
  for (let i = 1; i < sorted.length; i++) assert.ok(sorted[i] - sorted[i - 1] >= 12 - 1e-9);
});

test("a tight fib range is spread so the ladder is legible", async () => {
  const { spreadLevels } = await import("../ui/src/drawings.js");
  const tight = spreadLevels([300, 302, 304, 306], 18);   // 2px apart on screen
  for (let i = 1; i < tight.length; i++) assert.ok(tight[i] - tight[i - 1] >= 18);
});

test("a roomy fib range is left exactly where the projection put it", async () => {
  const { spreadLevels } = await import("../ui/src/drawings.js");
  const roomy = [200, 260, 320, 380];
  assert.deepEqual(spreadLevels(roomy, 18), roomy);
});

test("spreading never moves a rung back toward its neighbour", async () => {
  const { spreadLevels } = await import("../ui/src/drawings.js");
  const out = spreadLevels([500, 100, 300], 20);
  assert.equal(out[1], 100);
  assert.equal(out[2], 300);
  assert.equal(out[0], 500);
});
