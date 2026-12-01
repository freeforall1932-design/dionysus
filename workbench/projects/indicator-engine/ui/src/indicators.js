// indicators.js — the engine's first real indicator set (CP-5/CP-6 seed).
//
// Written from the published definitions (Wilder 1978 for RMA/RSI, Appel for
// MACD, Bollinger for the bands). No source is copied; see specs/ for the steps.
// Every function here is pure: bars in, arrays out, warm-up is null.

const DEFAULT_SETTINGS = {
  ema: { length: 20 },
  sma: { length: 20 },
  bb: { length: 20, mult: 2 },
  rsi: { length: 14 },
  macd: { fast: 12, slow: 26, signal: 9 },
};

export const INDICATORS = {
  ema: {
    label: "EMA", pane: "main", defaults: DEFAULT_SETTINGS.ema,
    plots: [{ id: "ema", label: "EMA", color: "#f0b90b", digits: 2 }],
  },
  sma: {
    label: "SMA", pane: "main", defaults: DEFAULT_SETTINGS.sma,
    plots: [{ id: "sma", label: "SMA", color: "#2196f3", digits: 2 }],
  },
  bb: {
    label: "Bollinger Bands", pane: "main", defaults: DEFAULT_SETTINGS.bb,
    plots: [
      { id: "basis", label: "Basis", color: "#ff9800", digits: 2, dashed: true },
      { id: "upper", label: "Upper", color: "#4caf50", digits: 2, lastValue: false },
      { id: "lower", label: "Lower", color: "#f44336", digits: 2, lastValue: false },
    ],
  },
  rsi: {
    label: "RSI", pane: "separate", defaults: DEFAULT_SETTINGS.rsi,
    plots: [{ id: "rsi", label: "RSI", color: "#ab47bc", digits: 2 }],
    levels: [70, 30],
  },
  macd: {
    label: "MACD", pane: "separate", defaults: DEFAULT_SETTINGS.macd,
    plots: [
      { id: "macd", label: "MACD", color: "#2196f3", digits: 4 },
      { id: "signal", label: "Signal", color: "#ff9800", digits: 4 },
      { id: "hist", label: "Hist", color: "#26a69a", digits: 4, style: "histogram" },
    ],
    levels: [0],
  },
};

// ---- primitives (each one gets a spec + tests before CP-6 is signed off) ----

export function sma(values, n) {
  const out = new Array(values.length).fill(null);
  let sum = 0;
  for (let i = 0; i < values.length; i += 1) {
    sum += values[i];
    if (i >= n) sum -= values[i - n];
    if (i >= n - 1) out[i] = sum / n;
  }
  return out;
}

/** α = 2/(n+1). Seeded with the SMA of the first n values (standard practice). */
export function ema(values, n) {
  const out = new Array(values.length).fill(null);
  if (values.length < n) return out;
  const a = 2 / (n + 1);
  let seed = 0;
  for (let i = 0; i < n; i += 1) seed += values[i];
  out[n - 1] = seed / n;
  for (let i = n; i < values.length; i += 1) out[i] = a * values[i] + (1 - a) * out[i - 1];
  return out;
}

/** Wilder's smoothing: α = 1/n, same SMA seed. RSI, ATR and ADX all use this. */
export function rma(values, n) {
  const out = new Array(values.length).fill(null);
  if (values.length < n) return out;
  let seed = 0;
  for (let i = 0; i < n; i += 1) seed += values[i];
  out[n - 1] = seed / n;
  for (let i = n; i < values.length; i += 1) out[i] = (out[i - 1] * (n - 1) + values[i]) / n;
  return out;
}

/** Population standard deviation over the trailing window. */
export function stdev(values, n) {
  const out = new Array(values.length).fill(null);
  for (let i = n - 1; i < values.length; i += 1) {
    let mean = 0;
    for (let j = i - n + 1; j <= i; j += 1) mean += values[j];
    mean /= n;
    let acc = 0;
    for (let j = i - n + 1; j <= i; j += 1) acc += (values[j] - mean) ** 2;
    out[i] = Math.sqrt(acc / n);
  }
  return out;
}

// ---- indicators ----

function closes(bars) { return bars.map((b) => b.close); }

function computeEMA(bars, s) { return { ema: ema(closes(bars), s.length) }; }
function computeSMA(bars, s) { return { sma: sma(closes(bars), s.length) }; }

function computeBB(bars, s) {
  const c = closes(bars);
  const basis = sma(c, s.length);
  const sd = stdev(c, s.length);
  const upper = basis.map((b, i) => (b === null ? null : b + s.mult * sd[i]));
  const lower = basis.map((b, i) => (b === null ? null : b - s.mult * sd[i]));
  return { basis, upper, lower };
}

function computeRSI(bars, s) {
  const c = closes(bars);
  const gains = [null];
  const losses = [null];
  for (let i = 1; i < c.length; i += 1) {
    const d = c[i] - c[i - 1];
    gains.push(Math.max(d, 0));
    losses.push(Math.max(-d, 0));
  }
  // RMA over the bar-to-bar changes; the first bar has no change, so the seed
  // consumes bars 1..n and the first RSI lands at index n.
  const g = rma(gains.slice(1), s.length);
  const l = rma(losses.slice(1), s.length);
  const out = new Array(c.length).fill(null);
  for (let i = 0; i < g.length; i += 1) {
    if (g[i] === null) continue;
    const rs = l[i] === 0 ? Infinity : g[i] / l[i];
    out[i + 1] = l[i] === 0 ? 100 : 100 - 100 / (1 + rs);
  }
  return { rsi: out };
}

function computeMACD(bars, s) {
  const c = closes(bars);
  const fast = ema(c, s.fast);
  const slow = ema(c, s.slow);
  const macd = c.map((_, i) => (fast[i] === null || slow[i] === null ? null : fast[i] - slow[i]));
  // Signal smooths the MACD line from its first non-null value onward.
  const first = macd.findIndex((v) => v !== null);
  const signal = new Array(c.length).fill(null);
  if (first >= 0) {
    const tail = rma(macd.slice(first), s.signal);
    tail.forEach((v, i) => { signal[first + i] = v; });
  }
  const hist = macd.map((m, i) => (m === null || signal[i] === null ? null : m - signal[i]));
  return { macd, signal, hist };
}

const COMPUTE = { ema: computeEMA, sma: computeSMA, bb: computeBB, rsi: computeRSI, macd: computeMACD };

export function computeIndicator(id, bars, settings = {}) {
  const s = { ...DEFAULT_SETTINGS[id], ...settings };
  const fn = COMPUTE[id];
  if (!fn) throw new Error(`unknown indicator ${id}`);
  return fn(bars, s);
}
