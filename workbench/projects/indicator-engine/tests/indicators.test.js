// indicators.test.js — the definitions the UI runs on, asserted before anyone
// calls them "verified". These are properties of the published math, not of any
// observed output; CP-7 checks observed output separately.

import test from "node:test";
import assert from "node:assert/strict";
import { computeIndicator, ema, rma, sma, stdev } from "../ui/src/indicators.js";

const bar = (i, close) => ({ time: i * 3600, open: close, high: close + 1, low: close - 1, close, volume: 1 });
const series = (n, f = (i) => 100 + i) => Array.from({ length: n }, (_, i) => bar(i, f(i)));

const firstIndex = (arr) => arr.findIndex((v) => v !== null);

test("sma: warm-up is a null prefix of exactly n-1", () => {
  const out = sma([1, 2, 3, 4, 5], 3);
  assert.deepEqual(out, [null, null, 2, 3, 4]);
  assert.equal(firstIndex(sma(Array(50).fill(7), 20)), 19);
});

test("ema: seeds with the SMA of the first n values, then recurses at 2/(n+1)", () => {
  const v = [10, 12, 14, 16, 18];
  const out = ema(v, 3);
  assert.equal(out[1], null);
  assert.equal(out[2], 12);                    // (10+12+14)/3
  const a = 2 / 4;
  assert.ok(Math.abs(out[3] - (a * 16 + (1 - a) * 12)) < 1e-12);
});

test("rma: Wilder smoothing uses alpha = 1/n", () => {
  const out = rma([2, 4, 6, 8], 2);
  assert.equal(out[1], 3);
  assert.equal(out[2], (3 * 1 + 6) / 2);
  assert.equal(out[3], ((4.5 * 1) + 8) / 2);
});

test("stdev: population stdev over the trailing window", () => {
  const out = stdev([1, 2, 3, 4], 3);
  assert.equal(out[1], null);
  assert.ok(Math.abs(out[2] - Math.sqrt(2 / 3)) < 1e-12);
  assert.deepEqual(stdev([5, 5, 5], 3), [null, null, 0]);
});

test("rsi: first value at index n, flat series is 100-safe, rising series → 100", () => {
  const up = computeIndicator("rsi", series(40, (i) => 100 + i), { length: 14 }).rsi;
  assert.equal(firstIndex(up), 14);
  assert.ok(Math.abs(up[39] - 100) < 1e-9, "monotonic rise must pin RSI at 100");
  const flat = computeIndicator("rsi", series(40, () => 100), { length: 14 }).rsi;
  assert.equal(flat[39], 100, "zero losses must not divide by zero");
});

test("macd: chain warm-up is slow-1 for macd, then +signal-1 for signal and hist", () => {
  const out = computeIndicator("macd", series(60), { fast: 12, slow: 26, signal: 9 });
  assert.equal(firstIndex(out.macd), 25);
  assert.equal(firstIndex(out.signal), 33);
  assert.equal(firstIndex(out.hist), 33);
  assert.ok(Math.abs(out.hist[59] - (out.macd[59] - out.signal[59])) < 1e-12);
});

test("bollinger: basis equals SMA and bands are symmetric around it", () => {
  const out = computeIndicator("bb", series(40), { length: 20, mult: 2 });
  assert.equal(firstIndex(out.basis), 19);
  const i = 39;
  assert.ok(Math.abs((out.upper[i] + out.lower[i]) / 2 - out.basis[i]) < 1e-9);
  assert.ok(out.upper[i] > out.basis[i] && out.lower[i] < out.basis[i]);
});

test("every series is exactly as long as the bars, and nulls only form a prefix", () => {
  const bars = series(80);
  for (const id of ["sma", "ema", "bb", "rsi", "macd"]) {
    const out = computeIndicator(id, bars, {});
    for (const [name, arr] of Object.entries(out)) {
      assert.equal(arr.length, bars.length, `${id}.${name} length`);
      let seen = false;
      for (const v of arr) {
        if (v !== null) seen = true;
        else assert.ok(!seen, `${id}.${name} has a null after a value`);
      }
    }
  }
});

test("empty and short series never throw, only return nulls", () => {
  for (const id of ["sma", "ema", "bb", "rsi", "macd"]) {
    const out = computeIndicator(id, [], {});
    for (const arr of Object.values(out)) assert.deepEqual(arr, []);
    const short = computeIndicator(id, series(3), {});
    for (const arr of Object.values(short)) assert.ok(arr.every((v) => v === null));
  }
});
