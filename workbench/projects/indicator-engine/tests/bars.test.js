// bars.test.js — the session and interval layer (E-6).
//
// Two kinds of assertion live here:
//   * mechanics — bucketing, gap detection, session keys, DST, overnight windows;
//   * the thing the mechanics exist for — a cumulative study must reset exactly
//     where a session opens, and nowhere else. The last test proves that with a
//     session-reset VWAP, which is the convention docs/conventions.md §4 has been
//     holding open since CP-0.
//
// No network, no clock reads: every instant below is a literal.

import test from "node:test";
import assert from "node:assert/strict";

import {
  INTERVALS,
  InputError,
  aggregateTicks,
  bucketEnd,
  bucketStart,
  createSession,
  detectGaps,
  fromChartBars,
  groupBySession,
  inSession,
  isAligned,
  parseInterval,
  sessionKey,
  sessionResetIndex,
  toChartBars,
} from "../src/index.js";

const iso = (ms) => new Date(ms).toISOString();
const at = (text) => Date.parse(text); // ISO-8601 UTC literal
const hour = 3_600_000;

const equities = () =>
  createSession({
    timezone: "America/New_York",
    open: "09:30",
    close: "16:00",
    weekdays: [1, 2, 3, 4, 5],
  });

const overnight = () =>
  createSession({
    timezone: "America/New_York",
    open: "18:00",
    close: "17:00",
    weekdays: [0, 1, 2, 3, 4], // Sunday evening → Thursday close
  });

const cryptoSpot = () => createSession({ continuous: true, timezone: "UTC" });

/* ------------------------------------------------------------- intervals */

test("parses every supported interval into milliseconds", () => {
  const expected = {
    "1m": 60_000,
    "5m": 300_000,
    "15m": 900_000,
    "30m": 1_800_000,
    "1h": 3_600_000,
    "4h": 14_400_000,
    "1d": 86_400_000,
    "1w": 604_800_000,
  };
  for (const [label, ms] of Object.entries(expected)) {
    const parsed = parseInterval(label);
    assert.equal(parsed.ms, ms, label);
    assert.equal(parsed.text, label);
  }
  assert.equal(parseInterval("1D").ms, INTERVALS["1d"], "case-insensitive");
  assert.equal(parseInterval(" 2h ").ms, 2 * hour, "surrounding whitespace");
});

for (const bad of ["", "0m", "-5m", "abc", "5", "1.5h", "2x", "h", "1mm", "  "]) {
  test(`rejects interval ${JSON.stringify(bad)}`, () => {
    assert.throws(() => parseInterval(bad), InputError);
  });
}

test("rejects a non-string interval and a non-positive duration", () => {
  assert.throws(() => parseInterval(60_000), InputError);
  assert.throws(() => bucketStart(0, 0), InputError);
  assert.throws(() => bucketStart(0, -1), InputError);
});

test("buckets are floored to the interval and anchored at the UTC epoch", () => {
  assert.equal(bucketStart(at("2026-11-30T14:37:12Z"), "1h"), at("2026-11-30T14:00:00Z"));
  assert.equal(bucketEnd(at("2026-11-30T14:37:12Z"), "1h"), at("2026-11-30T15:00:00Z"));
  assert.equal(bucketEnd(at("2026-11-30T00:00:00Z"), "1d"), at("2026-12-01T00:00:00Z"), "1d buckets start at 00:00 UTC");
  assert.equal(bucketStart(at("2026-11-30T00:00:00Z"), "1w") % INTERVALS["1w"], 0);
  assert.ok(isAligned(at("2026-11-30T14:00:00Z"), "1h"));
  assert.ok(!isAligned(at("2026-11-30T14:00:01Z"), "1h"));
});

/* --------------------------------------------------------------- ticks */

const tick = (t, p, q = 1) => ({ t: at(t), p, q });

test("aggregates prints into OHLCV bars", () => {
  const ticks = [
    tick("2026-11-30T14:00:05Z", 100, 2),
    tick("2026-11-30T14:10:00Z", 103, 1),
    tick("2026-11-30T14:20:00Z", 99, 4),
    tick("2026-11-30T14:30:00Z", 101, 3),
    tick("2026-11-30T15:00:00Z", 104, 5),
  ];
  const bars = aggregateTicks(ticks, "1h");
  assert.equal(bars.length, 2);
  assert.deepEqual(bars[0], { t: at("2026-11-30T14:00:00Z"), o: 100, h: 103, l: 99, c: 101, v: 10 });
  assert.deepEqual(bars[1], { t: at("2026-11-30T15:00:00Z"), o: 104, h: 104, l: 104, c: 104, v: 5 });
});

test("sorts out-of-order prints and keeps equal timestamps in arrival order", () => {
  const bars = aggregateTicks(
    [tick("2026-11-30T14:50:00Z", 102, 1), tick("2026-11-30T14:01:00Z", 100, 1), tick("2026-11-30T14:01:00Z", 101, 1)],
    "1h",
  );
  assert.equal(bars.length, 1);
  assert.deepEqual(bars[0], { t: at("2026-11-30T14:00:00Z"), o: 100, h: 102, l: 100, c: 102, v: 3 });
});

test("invents no bar for a bucket with no prints", () => {
  const bars = aggregateTicks([tick("2026-11-30T14:00:00Z", 100), tick("2026-11-30T17:00:00Z", 101)], "1h");
  assert.deepEqual(bars.map((b) => iso(b.t)), ["2026-11-30T14:00:00.000Z", "2026-11-30T17:00:00.000Z"]);
  assert.equal(aggregateTicks([], "1h").length, 0);
});

test("drops prints outside the session when one is given", () => {
  const bars = aggregateTicks(
    [
      tick("2026-11-30T13:00:00Z", 100), // 08:00 New York, pre-market
      tick("2026-11-30T14:30:00Z", 101), // 09:30 New York, open
      tick("2026-11-30T21:30:00Z", 102), // 16:30 New York, after the close
    ],
    "1h",
    { session: equities() },
  );
  assert.deepEqual(bars.map((b) => b.o), [101]);
});

test("rejects malformed ticks instead of silently dropping them", () => {
  assert.throws(() => aggregateTicks(null, "1h"), InputError);
  assert.throws(() => aggregateTicks([null], "1h"), InputError);
  assert.throws(() => aggregateTicks([{ t: at("2026-11-30T14:00:00Z") }], "1h"), InputError);
  assert.throws(() => aggregateTicks([{ t: Number.NaN, p: 1 }], "1h"), InputError);
  assert.throws(() => aggregateTicks([{ t: at("2026-11-30T14:00:00Z"), p: 1, q: "x" }], "1h"), InputError);
});

/* ---------------------------------------------------------------- gaps */

const hourly = (startIso, count, stepHours = 1) =>
  Array.from({ length: count }, (_, i) => ({ t: at(startIso) + i * stepHours * hour }));

test("a contiguous series has no gaps", () => {
  assert.deepEqual(detectGaps(hourly("2026-11-30T14:00:00Z", 6), "1h"), []);
});

test("reports the hole, not a fabricated bar", () => {
  const bars = hourly("2026-11-30T14:00:00Z", 3).concat(hourly("2026-11-30T19:00:00Z", 1));
  const gaps = detectGaps(bars, "1h");
  assert.equal(gaps.length, 1);
  assert.equal(gaps[0].missing, 2, "18:00 and 19:00 → two bars absent between 16:00 and 19:00");
  assert.equal(gaps[0].spansSessions, null, "no session given, so the question is not answered");
});

test("flags a gap that crosses a session boundary when a session is given", () => {
  const bars = hourly("2026-11-30T20:00:00Z", 1).concat(hourly("2026-12-01T14:00:00Z", 1));
  const [overnightGap] = detectGaps(bars, "1h", { session: equities() });
  assert.equal(overnightGap.spansSessions, true, "20:00Z Monday → 14:30Z Tuesday is two sessions");
  const sameDay = detectGaps(hourly("2026-11-30T15:00:00Z", 1).concat(hourly("2026-11-30T18:00:00Z", 1)), "1h", {
    session: equities(),
  });
  assert.equal(sameDay[0].spansSessions, false);
});

test("refuses a series that does not advance by at least one interval", () => {
  assert.throws(() => detectGaps([{ t: at("2026-11-30T14:00:00Z") }, { t: at("2026-11-30T14:30:00Z") }], "1h"), InputError);
});

/* ------------------------------------------------------------ sessions */

test("rejects nonsense session specs", () => {
  assert.throws(() => createSession({ timezone: "Mars/Olympus" }), InputError);
  assert.throws(() => createSession({ weekdays: [] }), InputError);
  assert.throws(() => createSession({ weekdays: [7] }), InputError);
  assert.throws(() => createSession({ open: "25:00", close: "16:00" }), InputError);
  assert.throws(() => createSession({ open: "09:70", close: "16:00" }), InputError);
  assert.throws(() => createSession({ open: "0930", close: "16:00" }), InputError);
  assert.equal(
    createSession({ timezone: "UTC", open: "9:30", close: "16:00" }).openMinutes,
    570,
    "a one-digit hour is accepted (09:30 == 9:30)",
  );
  assert.throws(() => createSession({ open: "09:30", close: "09:30" }), InputError, "use continuous");
});

test("an equity session keys by the exchange's calendar day", () => {
  const s = equities();
  assert.equal(sessionKey(s, at("2026-11-30T14:30:00Z")), "2026-11-30", "09:30 EST is the first bar");
  assert.equal(sessionKey(s, at("2026-11-30T13:29:00Z")), null, "one minute before the open");
  assert.equal(sessionKey(s, at("2026-11-30T20:59:00Z")), "2026-11-30", "15:59 EST");
  assert.equal(sessionKey(s, at("2026-11-30T21:00:00Z")), null, "16:00 EST is exclusive");
  assert.equal(sessionKey(s, at("2026-12-05T15:00:00Z")), null, "Saturday");
  assert.ok(inSession(s, at("2026-11-30T15:00:00Z")));
  assert.ok(!inSession(s, at("2026-11-30T23:00:00Z")));
});

test("the boundary follows the exchange clock across both DST changes, not a fixed UTC offset", () => {
  const s = equities();
  // Standard time: 09:30 EST = 14:30Z. Daylight time: 09:30 EDT = 13:30Z.
  assert.equal(sessionKey(s, at("2026-01-15T14:30:00Z")), "2026-01-15", "winter open, 14:30Z");
  assert.equal(sessionKey(s, at("2026-01-15T13:30:00Z")), null, "winter: 13:30Z is 08:30, closed");

  // Spring forward 2026-03-08 (Sunday). Friday before / Monday after.
  assert.equal(sessionKey(s, at("2026-03-06T14:30:00Z")), "2026-03-06", "Friday, still EST");
  assert.equal(sessionKey(s, at("2026-03-09T13:30:00Z")), "2026-03-09", "Monday, now EDT — one hour earlier");
  assert.equal(sessionKey(s, at("2026-03-09T14:30:00Z")), "2026-03-09", "still inside the session");

  // Fall back 2026-11-01 (Sunday). Thursday before / Monday after.
  assert.equal(sessionKey(s, at("2026-10-29T13:30:00Z")), "2026-10-29", "Thursday, still EDT");
  assert.equal(sessionKey(s, at("2026-11-02T13:30:00Z")), null, "Monday: 13:30Z is now 08:30 EST");
  assert.equal(sessionKey(s, at("2026-11-02T14:30:00Z")), "2026-11-02", "Monday open shifted back an hour");
});

test("a continuous market keys by the calendar date and is never closed", () => {
  const s = cryptoSpot();
  assert.equal(sessionKey(s, at("2026-11-30T23:59:59Z")), "2026-11-30");
  assert.equal(sessionKey(s, at("2026-12-01T00:00:01Z")), "2026-12-01");
  assert.equal(sessionKey(s, at("2026-11-30T03:00:00Z")), "2026-11-30");
  assert.ok(inSession(s, at("2026-12-05T03:00:00Z")), "a Saturday is still a session for 24/7 crypto");
});

test("an overnight window belongs to the day it opened", () => {
  const s = overnight();
  assert.equal(sessionKey(s, at("2026-11-30T02:00:00Z")), "2026-11-29", "21:00 EST Sunday, opened Sunday");
  assert.equal(sessionKey(s, at("2026-11-30T23:00:00Z")), "2026-11-30", "18:00 EST Monday, opened Monday");
  assert.equal(sessionKey(s, at("2026-11-30T21:30:00Z")), "2026-11-29", "16:30 EST Monday, still Sunday's session");
  assert.equal(sessionKey(s, at("2026-11-30T22:30:00Z")), null, "17:30 EST, the daily break");
  assert.equal(sessionKey(s, at("2026-12-05T15:00:00Z")), null, "Saturday: closed since Friday 17:00");
});

/* ------------------------------------------- where a cumulative series resets */

test("reset points are the first bar of each session, and nothing else", () => {
  const s = equities();
  const bars = [
    ...hourly("2026-11-30T14:30:00Z", 3), // Monday 09:30, 10:30, 11:30
    ...hourly("2026-12-01T14:30:00Z", 2), // Tuesday 09:30, 10:30
  ];
  assert.deepEqual(sessionResetIndex(bars, s), [0, 3]);
});

test("a continuous series resets exactly once", () => {
  assert.deepEqual(sessionResetIndex(hourly("2026-11-30T14:00:00Z", 5), cryptoSpot()), [0]);
});

test("out-of-session bars never merge into one phantom session", () => {
  const s = equities();
  const bars = [
    { t: at("2026-11-30T12:00:00Z") }, // closed
    { t: at("2026-11-30T13:00:00Z") }, // closed
    { t: at("2026-11-30T14:30:00Z") }, // open
  ];
  assert.deepEqual(sessionResetIndex(bars, s), [0, 1, 2], "each closed bar is its own boundary; the open starts one");
});

test("groups are contiguous, ordered, and lossless for in-session bars", () => {
  const s = equities();
  const bars = [
    ...hourly("2026-11-30T14:30:00Z", 2),
    { t: at("2026-11-30T23:00:00Z") }, // outside
    ...hourly("2026-12-01T14:30:00Z", 2),
  ];
  const groups = groupBySession(bars, s);
  assert.deepEqual(groups.map((g) => g.key), ["2026-11-30", "2026-12-01"]);
  assert.deepEqual(groups.map((g) => [g.start, g.end]), [[0, 2], [3, 5]]);
  assert.equal(groups.flatMap((g) => g.bars).length, 4, "the out-of-session bar is dropped by default");
  assert.deepEqual(
    groupBySession(bars, s, { includeOutside: true }).flatMap((g) => g.bars),
    bars,
    "with includeOutside nothing is lost",
  );
});

/* -------------------------------------------------- the convention it closes */

test("a session-reset VWAP restarts at the open; a continuous one does not", () => {
  // Two equity sessions, three hourly bars each, chart-shaped input (seconds, long fields).
  const chartBars = [
    { time: at("2026-11-30T14:30:00Z") / 1000, open: 100, high: 101, low: 99, close: 100.5, volume: 10 },
    { time: at("2026-11-30T15:30:00Z") / 1000, open: 100.5, high: 102, low: 100, close: 101.5, volume: 20 },
    { time: at("2026-11-30T16:30:00Z") / 1000, open: 101.5, high: 103, low: 101, close: 102.5, volume: 30 },
    { time: at("2026-12-01T14:30:00Z") / 1000, open: 200, high: 202, low: 198, close: 201, volume: 40 },
    { time: at("2026-12-01T15:30:00Z") / 1000, open: 201, high: 203, low: 200, close: 202, volume: 50 },
    { time: at("2026-12-01T16:30:00Z") / 1000, open: 202, high: 204, low: 201, close: 203, volume: 60 },
  ];
  const bars = fromChartBars(chartBars);
  assert.deepEqual(toChartBars(bars), chartBars, "the adapter round-trips");

  const typical = bars.map((b) => (b.h + b.l + b.c) / 3);
  const resets = new Set(sessionResetIndex(bars, equities()));

  const sessionReset = [];
  let pv = 0;
  let vol = 0;
  bars.forEach((_, i) => {
    if (resets.has(i)) {
      pv = 0;
      vol = 0;
    }
    pv += typical[i] * bars[i].v;
    vol += bars[i].v;
    sessionReset.push(pv / vol);
  });

  // Continuous: cumulative from the very first bar.
  const continuous = [];
  pv = 0;
  vol = 0;
  bars.forEach((_, i) => {
    pv += typical[i] * bars[i].v;
    vol += bars[i].v;
    continuous.push(pv / vol);
  });

  assert.equal(resets.size, 2, "one reset per session");
  assert.equal(sessionReset[3], typical[3], "the reset series starts Tuesday at Tuesday's own bar");
  assert.notEqual(continuous[3], sessionReset[3], "the continuous series carries Monday's volume forward");
  assert.ok(Math.abs(continuous[3] - sessionReset[3]) > 1, "and the difference is visible, not a rounding artefact");
  assert.deepEqual(sessionReset.slice(0, 3), continuous.slice(0, 3), "the first session is identical either way");
});
