// bars.js — the session and interval layer (CP-5 / E-6).
//
// TradingView keeps this separate from studies: `studylib.sdk` ships
// `SessionsSpec`, `IntradayBarBuilder`, `MultidayBarBuilder` and `BusinessDay`,
// and the studies never build bars themselves (see
// docs/how-tradingview-works-2026-11-30.md §4). We mirror that split for a
// reason that is not cosmetic: a cumulative study has to know *where to reset*,
// and "midnight" is not a fact about a market — it is a fact about a session.
//
// Everything here is a pure function: no clock, no network, no filesystem. The
// caller passes timestamps. Intervals are fixed-duration buckets anchored to the
// Unix epoch in UTC; sessions are calendar windows in a named IANA timezone.
//
// Canonical bar shape is the one in src/index.js: { t, o, h, l, c, v? }, `t` in
// milliseconds. The chart layer uses seconds and long field names, so the two
// converters at the bottom exist rather than a second convention.

import { InputError } from "./index.js";

/** Fixed-duration intervals, in milliseconds. `1w` is 7×24h, not a calendar week. */
export const INTERVALS = Object.freeze({
  "1m": 60_000,
  "5m": 300_000,
  "15m": 900_000,
  "30m": 1_800_000,
  "1h": 3_600_000,
  "4h": 14_400_000,
  "1d": 86_400_000,
  "1w": 604_800_000,
});

const INTERVAL_RE = /^(\d+)([mhdw])$/i;

/**
 * Parse an interval label into its duration.
 *
 * @param {string} text e.g. "1m", "15m", "4h", "1d", "1w"
 * @returns {{ text: string, value: number, unit: string, ms: number }}
 */
export function parseInterval(text) {
  if (typeof text !== "string") throw new InputError("interval must be a string");
  const m = INTERVAL_RE.exec(text.trim());
  if (!m) throw new InputError(`unsupported interval: ${JSON.stringify(text)}`);
  const value = Number(m[1]);
  const unit = m[2].toLowerCase();
  if (!Number.isInteger(value) || value < 1) {
    throw new InputError(`interval ${text}: value must be a positive integer`);
  }
  const ms = value * INTERVALS[`1${unit}`];
  return { text: `${value}${unit}`, value, unit, ms };
}

/** Duration in milliseconds; accepts a label or a duration. */
function intervalMs(interval) {
  if (typeof interval === "number") {
    if (!Number.isFinite(interval) || interval <= 0) throw new InputError("interval must be > 0");
    return interval;
  }
  return parseInterval(interval).ms;
}

/** Start of the bucket that `tMs` falls in (floored to the interval, anchored at epoch 0 UTC). */
export function bucketStart(tMs, interval) {
  const ms = intervalMs(interval);
  assertTime(tMs, "t");
  return Math.floor(tMs / ms) * ms;
}

/** End of the bucket that `tMs` falls in, exclusive. */
export function bucketEnd(tMs, interval) {
  return bucketStart(tMs, interval) + intervalMs(interval);
}

/** True when `tMs` sits exactly on a bucket boundary. */
export function isAligned(tMs, interval) {
  return bucketStart(tMs, interval) === tMs;
}

function assertTime(tMs, name) {
  if (!Number.isFinite(tMs)) throw new InputError(`${name} must be a finite millisecond timestamp`);
}

/* ------------------------------------------------------------------ ticks */

/**
 * Aggregate prints into bars. Buckets with no prints produce no bar: this layer
 * never invents prices (that is `detectGaps`' job — report, do not fabricate).
 *
 * Ticks are sorted by time before bucketing, because an exchange feed's ordering
 * is not a promise. Equal timestamps keep their arrival order.
 *
 * @param {{ t: number, p: number, q?: number }[]} ticks
 * @param {string|number} interval
 * @param {{ session?: object }} [opts] when a session is given, prints outside it are dropped
 * @returns {{ t: number, o: number, h: number, l: number, c: number, v: number }[]}
 */
export function aggregateTicks(ticks, interval, opts = {}) {
  if (!Array.isArray(ticks)) throw new InputError("ticks must be an array");
  const ms = intervalMs(interval);
  const { session = null } = opts;

  const kept = [];
  for (let i = 0; i < ticks.length; i += 1) {
    const tick = ticks[i];
    if (tick === null || typeof tick !== "object") throw new InputError(`tick ${i} is not an object`);
    assertTime(tick.t, `tick ${i}.t`);
    if (typeof tick.p !== "number" || !Number.isFinite(tick.p)) {
      throw new InputError(`tick ${i}.p must be a finite number`);
    }
    const q = tick.q ?? 0;
    if (typeof q !== "number" || !Number.isFinite(q)) throw new InputError(`tick ${i}.q must be a finite number`);
    if (session && sessionKey(session, tick.t) === null) continue;
    kept.push({ t: tick.t, p: tick.p, q });
  }
  kept.sort((a, b) => a.t - b.t);

  const out = [];
  let current = null;
  for (const tick of kept) {
    const start = Math.floor(tick.t / ms) * ms;
    if (current === null || current.t !== start) {
      if (current !== null) out.push(current);
      current = { t: start, o: tick.p, h: tick.p, l: tick.p, c: tick.p, v: tick.q };
    } else {
      current.h = Math.max(current.h, tick.p);
      current.l = Math.min(current.l, tick.p);
      current.c = tick.p;
      current.v += tick.q;
    }
  }
  if (current !== null) out.push(current);
  return out;
}

/**
 * Report the holes in a series. Reporting only: the engine consumes the bars it
 * is given (docs/conventions.md §6), so a gap is something the caller decides
 * about — flatten, reindex, or ignore.
 *
 * @param {{ t: number }[]} bars
 * @param {string|number} interval
 * @param {{ session?: object }} [opts]
 * @returns {{ after: number, before: number, missing: number, spansSessions: boolean|null }[]}
 */
export function detectGaps(bars, interval, opts = {}) {
  if (!Array.isArray(bars)) throw new InputError("bars must be an array");
  const ms = intervalMs(interval);
  const { session = null } = opts;
  const gaps = [];
  for (let i = 1; i < bars.length; i += 1) {
    assertTime(bars[i - 1]?.t, `bar ${i - 1}.t`);
    assertTime(bars[i]?.t, `bar ${i}.t`);
    const delta = bars[i].t - bars[i - 1].t;
    if (delta < ms) throw new InputError(`bar ${i}: timestamps are not increasing by at least one interval`);
    if (delta === ms) continue;
    gaps.push({
      after: bars[i - 1].t,
      before: bars[i].t,
      missing: Math.round(delta / ms) - 1,
      spansSessions: session ? sessionKey(session, bars[i - 1].t) !== sessionKey(session, bars[i].t) : null,
    });
  }
  return gaps;
}

/* --------------------------------------------------------------- sessions */

const WEEKDAY_INDEX = { Sun: 0, Mon: 1, Tue: 2, Wed: 3, Thu: 4, Fri: 5, Sat: 6 };
const formatters = new Map();

function formatterFor(timezone) {
  if (!formatters.has(timezone)) {
    formatters.set(
      timezone,
      new Intl.DateTimeFormat("en-US", {
        timeZone: timezone,
        hourCycle: "h23",
        weekday: "short",
        year: "numeric",
        month: "2-digit",
        day: "2-digit",
        hour: "2-digit",
        minute: "2-digit",
      }),
    );
  }
  return formatters.get(timezone);
}

/** Local calendar parts of an instant: the only place a timezone is consulted. */
function localParts(timezone, tMs) {
  const parts = {};
  for (const { type, value } of formatterFor(timezone).formatToParts(new Date(tMs))) {
    parts[type] = value;
  }
  const hour = Number(parts.hour) % 24; // some engines render midnight as 24
  return {
    year: Number(parts.year),
    month: Number(parts.month),
    day: Number(parts.day),
    hour,
    minute: Number(parts.minute),
    minutes: hour * 60 + Number(parts.minute),
    weekday: WEEKDAY_INDEX[parts.weekday],
  };
}

function dayKeyFromExactDate(year, month, day) {
  return `${String(year).padStart(4, "0")}-${String(month).padStart(2, "0")}-${String(day).padStart(2, "0")}`;
}

function shiftDayKey(ms, days) {
  const d = new Date(ms + days * 86_400_000);
  return dayKeyFromExactDate(d.getUTCFullYear(), d.getUTCMonth() + 1, d.getUTCDate());
}

function parseClock(text, name) {
  const m = /^(\d{1,2}):(\d{2})$/.exec(String(text).trim());
  if (!m) throw new InputError(`${name} must be "HH:MM"`);
  const h = Number(m[1]);
  const min = Number(m[2]);
  if (h > 23 || min > 59) throw new InputError(`${name} is out of range: ${text}`);
  return h * 60 + min;
}

/**
 * Describe a market's trading window.
 *
 * - Intraday equities: `{ timezone: "America/New_York", open: "09:30", close: "16:00", weekdays: [1,2,3,4,5] }`
 * - Overnight futures: `{ timezone: "America/New_York", open: "18:00", close: "17:00", weekdays: [0,1,2,3,4] }`
 *   (a session that opens Sunday evening keys as Sunday's date)
 * - Crypto spot: `{ continuous: true }` — 24/7, so the key is just the calendar
 *   date in the session's timezone, and nothing is ever "outside".
 *
 * @returns {Readonly<object>} a frozen session spec, passed to the functions below
 */
export function createSession(spec = {}) {
  const {
    timezone = "UTC",
    open = "00:00",
    close = "24:00",
    weekdays = [0, 1, 2, 3, 4, 5, 6],
    continuous = false,
  } = spec;

  try {
    formatterFor(timezone);
  } catch {
    throw new InputError(`unknown timezone: ${JSON.stringify(timezone)}`);
  }
  if (!Array.isArray(weekdays) || weekdays.length === 0) {
    throw new InputError("weekdays must be a non-empty array of 0..6 (Sun..Sat)");
  }
  for (const d of weekdays) {
    if (!Number.isInteger(d) || d < 0 || d > 6) throw new InputError(`weekdays entry ${JSON.stringify(d)} is not 0..6`);
  }

  if (continuous) {
    return Object.freeze({ continuous: true, timezone, weekdays: Object.freeze([...weekdays].sort()) });
  }

  const openMinutes = parseClock(open, "open");
  const closeMinutes = close === "24:00" ? 24 * 60 : parseClock(close, "close");
  if (openMinutes === closeMinutes) {
    throw new InputError("open and close are the same minute; use { continuous: true } for a 24-hour market");
  }
  return Object.freeze({
    continuous: false,
    timezone,
    open,
    close,
    openMinutes,
    closeMinutes,
    weekdays: Object.freeze([...weekdays].sort()),
  });
}

/**
 * Which session does this instant belong to?
 *
 * @param {object} session from `createSession`
 * @param {number} tMs epoch milliseconds
 * @returns {string|null} `YYYY-MM-DD` of the session's *opening* day, or null when the market is shut
 */
export function sessionKey(session, tMs) {
  if (!session || typeof session !== "object") throw new InputError("session is required");
  assertTime(tMs, "t");
  const p = localParts(session.timezone, tMs);

  if (session.continuous) {
    const key = dayKeyFromExactDate(p.year, p.month, p.day);
    return session.weekdays.includes(p.weekday) ? key : null;
  }

  const today = dayKeyFromExactDate(p.year, p.month, p.day);
  const middayAnchor = Date.UTC(p.year, p.month - 1, p.day);

  if (session.openMinutes < session.closeMinutes) {
    const inside = p.minutes >= session.openMinutes && p.minutes < session.closeMinutes;
    if (!inside || !session.weekdays.includes(p.weekday)) return null;
    return today;
  }

  // Overnight window: it belongs to the day it opened, which may be yesterday.
  if (p.minutes >= session.openMinutes) {
    return session.weekdays.includes(p.weekday) ? today : null;
  }
  if (p.minutes < session.closeMinutes) {
    const openedOn = shiftDayKey(middayAnchor, -1);
    const openedWeekday = (p.weekday + 6) % 7;
    return session.weekdays.includes(openedWeekday) ? openedOn : null;
  }
  return null;
}

/** Convenience: is the market open at this instant? */
export function inSession(session, tMs) {
  return sessionKey(session, tMs) !== null;
}

/**
 * Index of every bar where a new session begins. This is the primitive a
 * cumulative study needs: VWAP resets wherever this returns true, and nowhere else.
 *
 * A bar that is outside every session is assigned a key of its own (`null`), so
 * two neighbouring out-of-session bars are never treated as one session.
 *
 * @param {{ t: number }[]} bars
 * @param {object} session
 * @returns {number[]} ascending indices; always contains 0 for a non-empty series
 */
export function sessionResetIndex(bars, session) {
  if (!Array.isArray(bars)) throw new InputError("bars must be an array");
  const resets = [];
  let previous;
  for (let i = 0; i < bars.length; i += 1) {
    assertTime(bars[i]?.t, `bar ${i}.t`);
    const key = sessionKey(session, bars[i].t);
    const marker = key === null ? `out:${i}` : key;
    if (i === 0 || marker !== previous) resets.push(i);
    previous = marker;
  }
  return resets;
}

/**
 * Split a series into contiguous session groups. Out-of-session bars are dropped
 * unless `includeOutside` is set — the caller usually wants one group per trading
 * day, and a group of nulls is not one.
 *
 * @param {{ t: number }[]} bars
 * @param {object} session
 * @param {{ includeOutside?: boolean }} [opts]
 * @returns {{ key: string|null, start: number, end: number, bars: object[] }[]} `end` is exclusive
 */
export function groupBySession(bars, session, opts = {}) {
  const { includeOutside = false } = opts;
  if (!Array.isArray(bars)) throw new InputError("bars must be an array");
  const groups = [];
  let current = null;
  for (let i = 0; i < bars.length; i += 1) {
    assertTime(bars[i]?.t, `bar ${i}.t`);
    const key = sessionKey(session, bars[i].t);
    if (key === null && !includeOutside) {
      current = null;
      continue;
    }
    if (current === null || current.key !== key) {
      current = { key, start: i, end: i + 1, bars: [bars[i]] };
      groups.push(current);
    } else {
      current.end = i + 1;
      current.bars.push(bars[i]);
    }
  }
  return groups;
}

/* ------------------------------------------------- adapters to the chart UI */

/**
 * The chart layer uses seconds and long field names (`time`, `open`, …); the
 * engine's contract is `{ t, o, h, l, c, v }` in milliseconds. One adapter, in
 * one place, rather than two conventions that drift.
 */
export function fromChartBars(bars) {
  if (!Array.isArray(bars)) throw new InputError("bars must be an array");
  return bars.map((b) => ({
    t: Math.round(Number(b.time ?? b.t ?? 0) * 1000),
    o: Number(b.open ?? b.o),
    h: Number(b.high ?? b.h),
    l: Number(b.low ?? b.l),
    c: Number(b.close ?? b.c),
    v: Number(b.volume ?? b.v ?? 0),
  }));
}

/** The inverse of `fromChartBars`. */
export function toChartBars(bars) {
  if (!Array.isArray(bars)) throw new InputError("bars must be an array");
  return bars.map((b) => ({
    time: Math.floor(b.t / 1000),
    open: b.o,
    high: b.h,
    low: b.l,
    close: b.c,
    volume: b.v ?? 0,
  }));
}
