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
