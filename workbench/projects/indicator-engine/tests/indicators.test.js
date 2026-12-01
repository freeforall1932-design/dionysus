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

/* ---- the expanded set (Path B): every study must honour the contract ---- */

import { INDICATOR_IDS, atr, trueRange, sum } from "../ui/src/indicators.js";

const wave = (n = 200) =>
  Array.from({ length: n }, (_, i) => {
    const base = 100 + Math.sin(i / 9) * 6 + i * 0.15;
    return { time: i * 3600, open: base, high: base + 1.2, low: base - 1.1, close: base + Math.sin(i / 2) * 0.5, volume: 100 + ((i * 37) % 60) };
  });

test("registry covers the requested indicator families", () => {
  const ids = INDICATOR_IDS;
  for (const id of ["sma", "ema", "wma", "hma", "vwma", "bb", "kc", "dc", "vwap"]) {
    assert.ok(ids.includes(id), `missing trend/volatility study ${id}`);
  }
  for (const id of ["rsi", "stoch", "macd", "cci", "williamsR", "momentum", "roc"]) {
    assert.ok(ids.includes(id), `missing momentum study ${id}`);
  }
  for (const id of ["adx", "supertrend", "ichimoku", "atr"]) {
    assert.ok(ids.includes(id), `missing strength study ${id}`);
  }
  assert.ok(ids.length >= 20, `expected 20+ studies, got ${ids.length}`);
});

test("every study returns full-length arrays and a null prefix", () => {
  const bars = wave();
  for (const id of INDICATOR_IDS) {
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

test("true range uses high-low on the first bar and |h-pc|,|l-pc| after", () => {
  const bars = [
    { time: 0, open: 10, high: 12, low: 9, close: 11 },
    { time: 1, open: 11, high: 15, low: 10, close: 14 },
  ];
  const tr = trueRange(bars);
  assert.equal(tr[0], 3);                       // 12 - 9
  assert.equal(tr[1], 5);                       // max(5, |15-11|=4, |10-11|=1) = 5
});

test("atr warm-up is length-1 and is positive on a real series", () => {
  const a = atr(wave(120), 14);
  assert.equal(a.findIndex((v) => v !== null), 13);
  assert.ok(a[60] > 0);
});

test("sum is a trailing window sum with a null prefix", () => {
  assert.deepEqual(sum([1, 2, 3, 4], 2), [null, 3, 5, 7]);
});

test("supertrend alternates direction and never sits on the wrong side", () => {
  const bars = wave(200);
  const out = computeIndicator("supertrend", bars, { length: 10, mult: 3 });
  const first = out.supertrend.findIndex((v) => v !== null);
  assert.ok(first >= 9, "supertrend must wait for ATR");
  let flips = 0;
  for (let i = first + 1; i < bars.length; i += 1) {
    if (out.direction[i] !== out.direction[i - 1]) flips += 1;
    if (out.direction[i] === 1) assert.ok(bars[i].close >= out.supertrend[i], `up-trend close below band at ${i}`);
    if (out.direction[i] === -1) assert.ok(bars[i].close <= out.supertrend[i], `down-trend close above band at ${i}`);
  }
  assert.ok(flips >= 1, "a 200-bar wave should flip at least once");
});

test("adx stays inside 0..100 and +DI/-DI are non-negative", () => {
  const out = computeIndicator("adx", wave(200), { length: 14 });
  for (let i = 30; i < 200; i += 1) {
    if (out.adx[i] !== null) assert.ok(out.adx[i] >= 0 && out.adx[i] <= 100, `adx out of range at ${i}`);
    if (out.plusDI[i] !== null) assert.ok(out.plusDI[i] >= 0);
    if (out.minusDI[i] !== null) assert.ok(out.minusDI[i] >= 0);
  }
});

test("rsi, stoch, williamsR stay inside their bands", () => {
  const bars = wave(200);
  const rsiOut = computeIndicator("rsi", bars, {}).rsi;
  const st = computeIndicator("stoch", bars, {});
  const wr = computeIndicator("williamsR", bars, {}).williamsR;
  for (let i = 30; i < 200; i += 1) {
    if (rsiOut[i] !== null) assert.ok(rsiOut[i] >= 0 && rsiOut[i] <= 100, `rsi ${rsiOut[i]} at ${i}`);
    if (st.k[i] !== null) assert.ok(st.k[i] >= 0 && st.k[i] <= 100, `%K ${st.k[i]} at ${i}`);
    if (wr[i] !== null) assert.ok(wr[i] >= -100 && wr[i] <= 0, `%R ${wr[i]} at ${i}`);
  }
});

test("stoch warm-up is a prefix: %K then %D", () => {
  const out = computeIndicator("stoch", wave(120), { length: 14, smoothK: 1, smoothD: 3 });
  assert.equal(out.k.findIndex((v) => v !== null), 13);
  assert.equal(out.d.findIndex((v) => v !== null), 15);
});

test("ichimoku plots obey their own warm-ups", () => {
  const out = computeIndicator("ichimoku", wave(200), { conversion: 9, base: 26, spanB: 52, displacement: 26 });
  assert.equal(out.tenkan.findIndex((v) => v !== null), 8);
  assert.equal(out.kijun.findIndex((v) => v !== null), 25);
  assert.equal(out.spanB.findIndex((v) => v !== null), 51);
  // spanA is the midpoint of tenkan and kijun
  const i = 100;
  assert.ok(Math.abs(out.spanA[i] - (out.tenkan[i] + out.kijun[i]) / 2) < 1e-9);
});

test("vwap is cumulative and starts at the first bar", () => {
  const out = computeIndicator("vwap", wave(50), {}).vwap;
  assert.equal(out.findIndex((v) => v !== null), 0);
  assert.ok(out[49] > 0);
});

test("donchian brackets the close and keltner brackets its basis", () => {
  const bars = wave(120);
  const dc = computeIndicator("dc", bars, { length: 20 });
  const kc = computeIndicator("kc", bars, { length: 20, mult: 2 });
  for (let i = 40; i < 120; i += 1) {
    assert.ok(dc.lower[i] <= bars[i].close && bars[i].close <= dc.upper[i], `donchian at ${i}`);
    assert.ok(kc.lower[i] < kc.basis[i] && kc.basis[i] < kc.upper[i], `keltner at ${i}`);
  }
});
