// indicators.js — the indicator set, from published definitions only.
//
// Every function is pure: bars in, full-length arrays out, warm-up is null.
// The maths is standard; the *conventions* (seeds, warm-up) are the interesting
// part and each one is asserted in tests/indicators.test.js.
//
// Sources are public: Wilder (1978) for RSI/ATR/ADX, Appel for MACD, Bollinger
// for the bands, Ichimoku Sanjin for the cloud, and the widely published
// Supertrend formulation. No product's source is used.

/* ------------------------------------------------------------- primitives */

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

/** α = 2/(n+1), seeded with the SMA of the first n values. */
export function ema(values, n) {
  const out = new Array(values.length).fill(null);
  if (n < 1 || values.length < n) return out;
  const a = 2 / (n + 1);
  let seed = 0;
  for (let i = 0; i < n; i += 1) seed += values[i];
  out[n - 1] = seed / n;
  for (let i = n; i < values.length; i += 1) out[i] = a * values[i] + (1 - a) * out[i - 1];
  return out;
}

/** Wilder's smoothing: α = 1/n, same SMA seed. RSI, ATR and ADX all use it. */
export function rma(values, n) {
  const out = new Array(values.length).fill(null);
  if (n < 1 || values.length < n) return out;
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

/** True range: first bar uses high-low (no previous close). */
export function trueRange(bars) {
  return bars.map((b, i) => {
    if (i === 0) return b.high - b.low;
    const pc = bars[i - 1].close;
    return Math.max(b.high - b.low, Math.abs(b.high - pc), Math.abs(b.low - pc));
  });
}

/** Wilder's RMA on true range. Warm-up n-1 for the seed, first value at n-1. */
export function atr(bars, n) {
  return rma(trueRange(bars), n);
}

/** Sum of the trailing window — the "cum" of a flat series. */
export function sum(values, n) {
  const out = new Array(values.length).fill(null);
  let acc = 0;
  for (let i = 0; i < values.length; i += 1) {
    acc += values[i];
    if (i >= n) acc -= values[i - n];
    if (i >= n - 1) out[i] = acc;
  }
  return out;
}

/* ------------------------------------------------------------ indicators */

function closes(bars) { return bars.map((b) => b.close); }
function highs(bars) { return bars.map((b) => b.high); }
function lows(bars) { return bars.map((b) => b.low); }

/* --- trend overlays --- */

function computeSMA(bars, s) { return { sma: sma(closes(bars), s.length) }; }
function computeEMA(bars, s) { return { ema: ema(closes(bars), s.length) }; }

function computeWMA(bars, s) {
  const c = closes(bars);
  const n = s.length;
  const denom = (n * (n + 1)) / 2;
  const out = new Array(c.length).fill(null);
  for (let i = n - 1; i < c.length; i += 1) {
    let acc = 0;
    for (let j = 0; j < n; j += 1) acc += c[i - j] * (n - j);
    out[i] = acc / denom;
  }
  return { wma: out };
}

function computeHMA(bars, s) {
  const c = closes(bars);
  const n = s.length;
  const half = Math.round(n / 2);
  const root = Math.round(Math.sqrt(n));
  const wmaHalf = computeWMA(bars, { length: half }).wma;
  const wmaFull = computeWMA(bars, { length: n }).wma;
  const raw = c.map((_, i) => (wmaHalf[i] === null || wmaFull[i] === null ? null : 2 * wmaHalf[i] - wmaFull[i]));
  const out = new Array(c.length).fill(null);
  const denom = (root * (root + 1)) / 2;
  for (let i = 0; i < c.length; i += 1) {
    let acc = 0;
    let ok = true;
    for (let j = 0; j < root; j += 1) {
      const v = raw[i - j];
      if (v === null || v === undefined) { ok = false; break; }
      acc += v * (root - j);
    }
    if (ok) out[i] = acc / denom;
  }
  return { hma: out };
}

function computeVWMA(bars, s) {
  const n = s.length;
  const pv = bars.map((b) => b.close * (b.volume ?? 0));
  const vol = bars.map((b) => b.volume ?? 0);
  const num = sum(pv, n);
  const den = sum(vol, n);
  return { vwma: num.map((x, i) => (x === null || !den[i] ? null : x / den[i])) };
}

/* --- volatility --- */

function computeBB(bars, s) {
  const c = closes(bars);
  const basis = sma(c, s.length);
  const sd = stdev(c, s.length);
  return {
    basis,
    upper: basis.map((b, i) => (b === null ? null : b + s.mult * sd[i])),
    lower: basis.map((b, i) => (b === null ? null : b - s.mult * sd[i])),
  };
}

function computeATR(bars, s) { return { atr: atr(bars, s.length) }; }

function computeKeltner(bars, s) {
  const basis = ema(closes(bars), s.length);
  const a = atr(bars, s.length);
  return {
    basis,
    upper: basis.map((b, i) => (b === null || a[i] === null ? null : b + s.mult * a[i])),
    lower: basis.map((b, i) => (b === null || a[i] === null ? null : b - s.mult * a[i])),
  };
}

function computeDonchian(bars, s) {
  const n = s.length;
  const up = new Array(bars.length).fill(null);
  const lo = new Array(bars.length).fill(null);
  const mid = new Array(bars.length).fill(null);
  for (let i = n - 1; i < bars.length; i += 1) {
    let h = -Infinity;
    let l = Infinity;
    for (let j = i - n + 1; j <= i; j += 1) {
      h = Math.max(h, bars[j].high);
      l = Math.min(l, bars[j].low);
    }
    up[i] = h; lo[i] = l; mid[i] = (h + l) / 2;
  }
  return { upper: up, middle: mid, lower: lo };
}

/* --- momentum --- */

function computeRSI(bars, s) {
  const c = closes(bars);
  const gains = [0];
  const losses = [0];
  for (let i = 1; i < c.length; i += 1) {
    const d = c[i] - c[i - 1];
    gains.push(Math.max(d, 0));
    losses.push(Math.max(-d, 0));
  }
  const g = rma(gains.slice(1), s.length);
  const l = rma(losses.slice(1), s.length);
  const out = new Array(c.length).fill(null);
  for (let i = 0; i < g.length; i += 1) {
    if (g[i] === null) continue;
    out[i + 1] = l[i] === 0 ? 100 : 100 - 100 / (1 + g[i] / l[i]);
  }
  return { rsi: out };
}

function computeStoch(bars, s) {
  const n = s.length;
  const raw = new Array(bars.length).fill(null);
  for (let i = n - 1; i < bars.length; i += 1) {
    let hh = -Infinity;
    let ll = Infinity;
    for (let j = i - n + 1; j <= i; j += 1) { hh = Math.max(hh, bars[j].high); ll = Math.min(ll, bars[j].low); }
    raw[i] = hh === ll ? 50 : (100 * (bars[i].close - ll)) / (hh - ll);
  }
  // %K = SMA of raw %K over smoothK (SMA(1) is the raw value, handled by slicing
  // from the first non-null so warm-up stays a prefix instead of leaking zeros).
  const smooth = (arr, period) => {
    const first = arr.findIndex((v) => v !== null);
    if (first < 0) return new Array(arr.length).fill(null);
    const out = new Array(arr.length).fill(null);
    sma(arr.slice(first), period).forEach((v, i) => { out[first + i] = v; });
    return out;
  };
  const k = s.smoothK > 1 ? smooth(raw, s.smoothK) : raw;
  const d = smooth(k, s.smoothD);
  return { k, d };
}

function computeMACD(bars, s) {
  const c = closes(bars);
  const fast = ema(c, s.fast);
  const slow = ema(c, s.slow);
  const macd = c.map((_, i) => (fast[i] === null || slow[i] === null ? null : fast[i] - slow[i]));
  const first = macd.findIndex((v) => v !== null);
  const signal = new Array(c.length).fill(null);
  if (first >= 0) {
    rma(macd.slice(first), s.signal).forEach((v, i) => { signal[first + i] = v; });
  }
  return { macd, signal, hist: macd.map((m, i) => (m === null || signal[i] === null ? null : m - signal[i])) };
}

function computeCCI(bars, s) {
  const n = s.length;
  const tp = bars.map((b) => (b.high + b.low + b.close) / 3);
  const mean = sma(tp, n);
  const out = new Array(bars.length).fill(null);
  for (let i = n - 1; i < bars.length; i += 1) {
    let dev = 0;
    for (let j = i - n + 1; j <= i; j += 1) dev += Math.abs(tp[j] - mean[i]);
    dev /= n;
    out[i] = dev === 0 ? 0 : (tp[i] - mean[i]) / (0.015 * dev);
  }
  return { cci: out };
}

function computeWilliamsR(bars, s) {
  const n = s.length;
  const out = new Array(bars.length).fill(null);
  for (let i = n - 1; i < bars.length; i += 1) {
    let hh = -Infinity;
    let ll = Infinity;
    for (let j = i - n + 1; j <= i; j += 1) { hh = Math.max(hh, bars[j].high); ll = Math.min(ll, bars[j].low); }
    out[i] = hh === ll ? -50 : (-100 * (hh - bars[i].close)) / (hh - ll);
  }
  return { williamsR: out };
}

function computeMomentum(bars, s) {
  const c = closes(bars);
  return { momentum: c.map((v, i) => (i < s.length ? null : v - c[i - s.length])) };
}

function computeROC(bars, s) {
  const c = closes(bars);
  return { roc: c.map((v, i) => (i < s.length || c[i - s.length] === 0 ? null : (100 * (v - c[i - s.length])) / c[i - s.length])) };
}

/* --- trend strength --- */

function computeADX(bars, s) {
  const n = s.length;
  const len = bars.length;
  const plusDM = new Array(len).fill(0);
  const minusDM = new Array(len).fill(0);
  for (let i = 1; i < len; i += 1) {
    const upMove = bars[i].high - bars[i - 1].high;
    const downMove = bars[i - 1].low - bars[i].low;
    plusDM[i] = upMove > downMove && upMove > 0 ? upMove : 0;
    minusDM[i] = downMove > upMove && downMove > 0 ? downMove : 0;
  }
  // Seed DM/TR from index 1..n, then Wilder-smooth.
  const tr = trueRange(bars);
  const trS = rma(tr.slice(1), n);
  const plusS = rma(plusDM.slice(1), n);
  const minusS = rma(minusDM.slice(1), n);
  const plusDI = trS.map((t, i) => (t === null || t === 0 ? null : (100 * plusS[i]) / t));
  const minusDI = trS.map((t, i) => (t === null || t === 0 ? null : (100 * minusS[i]) / t));
  const dx = plusDI.map((p, i) => {
    if (p === null || minusDI[i] === null) return null;
    const sumDI = p + minusDI[i];
    return sumDI === 0 ? 0 : (100 * Math.abs(p - minusDI[i])) / sumDI;
  });
  const firstDx = dx.findIndex((v) => v !== null);
  const adxArr = new Array(len).fill(null);
  if (firstDx >= 0) {
    rma(dx.slice(firstDx), n).forEach((v, i) => { adxArr[firstDx + i + 1] = v; });
  }
  // Shift DI back by one so indices line up with bars (the rma slice dropped bar 0).
  const shift = (arr) => { const o = new Array(len).fill(null); arr.forEach((v, i) => { if (v !== null) o[i + 1] = v; }); return o; };
  return { adx: adxArr, plusDI: shift(plusDI), minusDI: shift(minusDI) };
}

/* --- Supertrend --- */

function computeSupertrend(bars, s) {
  const n = s.mult;
  const period = s.length;
  const a = atr(bars, period);
  const len = bars.length;
  const dir = new Array(len).fill(null);   // +1 up-trend, -1 down-trend
  const line = new Array(len).fill(null);
  let upperPrev = null;
  let lowerPrev = null;
  let trend = 1;

  for (let i = 0; i < len; i += 1) {
    if (a[i] === null) continue;
    const mid = (bars[i].high + bars[i].low) / 2;
    let upper = mid + n * a[i];
    let lower = mid - n * a[i];

    if (i > 0 && upperPrev !== null && bars[i - 1].close <= upperPrev) upper = Math.min(upper, upperPrev);
    if (i > 0 && lowerPrev !== null && bars[i - 1].close >= lowerPrev) lower = Math.max(lower, lowerPrev);

    if (i > 0 && a[i - 1] !== null) {
      if (trend === 1 && bars[i].close < lower) trend = -1;
      else if (trend === -1 && bars[i].close > upper) trend = 1;
    }
    dir[i] = trend;
    line[i] = trend === 1 ? lower : upper;
    upperPrev = upper;
    lowerPrev = lower;
  }
  return { supertrend: line, direction: dir };
}

/* --- Ichimoku --- */

function computeIchimoku(bars, s) {
  const len = bars.length;
  const mid = (n) => {
    const out = new Array(len).fill(null);
    for (let i = n - 1; i < len; i += 1) {
      let hh = -Infinity;
      let ll = Infinity;
      for (let j = i - n + 1; j <= i; j += 1) { hh = Math.max(hh, bars[j].high); ll = Math.min(ll, bars[j].low); }
      out[i] = (hh + ll) / 2;
    }
    return out;
  };
  // Displacement: the cloud is plotted forward by `displacement` bars. We keep the
  // series aligned to the bar it *belongs* to and let the renderer shift it, which
  // keeps every array exactly bars.length long (see docs/conventions.md §5).
  const tenkan = mid(s.conversion);
  const kijun = mid(s.base);
  const spanBRaw = mid(s.spanB);
  const spanA = tenkan.map((t, i) => (t === null || kijun[i] === null ? null : (t + kijun[i]) / 2));
  const spanB = spanBRaw;
  return { tenkan, kijun, spanA, spanB, chikou: closes(bars) };
}

/* --- volume --- */

function computeVWAP(bars, s) {
  // Continuous (crypto) VWAP: cumulative typical price × volume from the first bar.
  // Session reset is a bar-layer concern — see docs/conventions.md §4.
  const typical = s.source === "hlc3"
    ? bars.map((b) => (b.high + b.low + b.close) / 3)
    : bars.map((b) => (b.high + b.low + 2 * b.close) / 4);
  let pv = 0;
  let vol = 0;
  const out = bars.map((b, i) => {
    const v = b.volume ?? 0;
    pv += typical[i] * v;
    vol += v;
    return vol === 0 ? null : pv / vol;
  });
  return { vwap: out };
}

/* --------------------------------------------------------------- registry */

const DEFAULT_SETTINGS = {
  sma: { length: 20 },
  ema: { length: 20 },
  wma: { length: 20 },
  hma: { length: 20 },
  vwma: { length: 20 },
  bb: { length: 20, mult: 2 },
  kc: { length: 20, mult: 2 },
  dc: { length: 20 },
  atr: { length: 14 },
  rsi: { length: 14 },
  stoch: { length: 14, smoothK: 1, smoothD: 3 },
  macd: { fast: 12, slow: 26, signal: 9 },
  cci: { length: 20 },
  williamsR: { length: 14 },
  momentum: { length: 10 },
  roc: { length: 9 },
  adx: { length: 14 },
  supertrend: { length: 10, mult: 3 },
  ichimoku: { conversion: 9, base: 26, spanB: 52, displacement: 26 },
  vwap: { source: "hlc3" },
};

export const INDICATORS = {
  sma: { label: "SMA", full: "Simple Moving Average", pane: "main", category: "trend", defaults: DEFAULT_SETTINGS.sma,
    plots: [{ id: "sma", label: "SMA", color: "#2196f3" }] },
  ema: { label: "EMA", full: "Exponential Moving Average", pane: "main", category: "trend", defaults: DEFAULT_SETTINGS.ema,
    plots: [{ id: "ema", label: "EMA", color: "#f0b90b" }] },
  wma: { label: "WMA", full: "Weighted Moving Average", pane: "main", category: "trend", defaults: DEFAULT_SETTINGS.wma,
    plots: [{ id: "wma", label: "WMA", color: "#9c27b0" }] },
  hma: { label: "HMA", full: "Hull Moving Average", pane: "main", category: "trend", defaults: DEFAULT_SETTINGS.hma,
    plots: [{ id: "hma", label: "HMA", color: "#00bcd4" }] },
  vwma: { label: "VWMA", full: "Volume Weighted Moving Average", pane: "main", category: "trend", defaults: DEFAULT_SETTINGS.vwma,
    plots: [{ id: "vwma", label: "VWMA", color: "#ff5722" }] },
  bb: { label: "Bollinger Bands", full: "Bollinger Bands", pane: "main", category: "volatility", defaults: DEFAULT_SETTINGS.bb,
    plots: [
      { id: "basis", label: "Basis", color: "#ff9800", dashed: true },
      { id: "upper", label: "Upper", color: "#4caf50", lastValue: false },
      { id: "lower", label: "Lower", color: "#f44336", lastValue: false },
    ] },
  kc: { label: "Keltner Channels", full: "Keltner Channels", pane: "main", category: "volatility", defaults: DEFAULT_SETTINGS.kc,
    plots: [
      { id: "basis", label: "Basis", color: "#ff9800", dashed: true },
      { id: "upper", label: "Upper", color: "#4caf50", lastValue: false },
      { id: "lower", label: "Lower", color: "#f44336", lastValue: false },
    ] },
  dc: { label: "Donchian Channels", full: "Donchian Channels", pane: "main", category: "volatility", defaults: DEFAULT_SETTINGS.dc,
    plots: [
      { id: "upper", label: "Upper", color: "#4caf50", lastValue: false },
      { id: "middle", label: "Middle", color: "#ff9800", dashed: true },
      { id: "lower", label: "Lower", color: "#f44336", lastValue: false },
    ] },
  supertrend: { label: "Supertrend", full: "Supertrend", pane: "main", category: "trend", defaults: DEFAULT_SETTINGS.supertrend,
    plots: [{ id: "supertrend", label: "ST", color: "#26a69a" }] },
  ichimoku: { label: "Ichimoku Cloud", full: "Ichimoku Cloud", pane: "main", category: "trend", defaults: DEFAULT_SETTINGS.ichimoku,
    plots: [
      { id: "tenkan", label: "Tenkan", color: "#2196f3" },
      { id: "kijun", label: "Kijun", color: "#f44336" },
      { id: "spanA", label: "Span A", color: "#4caf50", lastValue: false },
      { id: "spanB", label: "Span B", color: "#ff9800", lastValue: false },
    ] },
  vwap: { label: "VWAP", full: "Volume Weighted Average Price", pane: "main", category: "volume", defaults: DEFAULT_SETTINGS.vwap,
    plots: [{ id: "vwap", label: "VWAP", color: "#e91e63" }] },

  rsi: { label: "RSI", full: "Relative Strength Index", pane: "separate", category: "momentum", defaults: DEFAULT_SETTINGS.rsi,
    plots: [{ id: "rsi", label: "RSI", color: "#ab47bc" }], levels: [70, 30], range: [0, 100] },
  stoch: { label: "Stochastic", full: "Stochastic Oscillator", pane: "separate", category: "momentum", defaults: DEFAULT_SETTINGS.stoch,
    plots: [{ id: "k", label: "%K", color: "#2196f3" }, { id: "d", label: "%D", color: "#ff9800" }], levels: [80, 20], range: [0, 100] },
  macd: { label: "MACD", full: "Moving Average Convergence Divergence", pane: "separate", category: "momentum", defaults: DEFAULT_SETTINGS.macd,
    plots: [
      { id: "macd", label: "MACD", color: "#2196f3" },
      { id: "signal", label: "Signal", color: "#ff9800" },
      { id: "hist", label: "Hist", color: "#26a69a", style: "histogram" },
    ], levels: [0] },
  cci: { label: "CCI", full: "Commodity Channel Index", pane: "separate", category: "momentum", defaults: DEFAULT_SETTINGS.cci,
    plots: [{ id: "cci", label: "CCI", color: "#cddc39" }], levels: [100, -100] },
  williamsR: { label: "Williams %R", full: "Williams Percent Range", pane: "separate", category: "momentum", defaults: DEFAULT_SETTINGS.williamsR,
    plots: [{ id: "williamsR", label: "%R", color: "#ff4081" }], levels: [-20, -80], range: [-100, 0] },
  momentum: { label: "Momentum", full: "Momentum", pane: "separate", category: "momentum", defaults: DEFAULT_SETTINGS.momentum,
    plots: [{ id: "momentum", label: "Mom", color: "#00bcd4" }], levels: [0] },
  roc: { label: "ROC", full: "Rate of Change", pane: "separate", category: "momentum", defaults: DEFAULT_SETTINGS.roc,
    plots: [{ id: "roc", label: "ROC", color: "#8bc34a" }], levels: [0] },
  adx: { label: "ADX / DMI", full: "Average Directional Index", pane: "separate", category: "trend", defaults: DEFAULT_SETTINGS.adx,
    plots: [
      { id: "adx", label: "ADX", color: "#f0b90b" },
      { id: "plusDI", label: "+DI", color: "#26a69a" },
      { id: "minusDI", label: "-DI", color: "#ef5350" },
    ], levels: [25], range: [0, 100] },
  atr: { label: "ATR", full: "Average True Range", pane: "separate", category: "volatility", defaults: DEFAULT_SETTINGS.atr,
    plots: [{ id: "atr", label: "ATR", color: "#ff7043" }] },
};

const COMPUTE = {
  sma: computeSMA, ema: computeEMA, wma: computeWMA, hma: computeHMA, vwma: computeVWMA,
  bb: computeBB, kc: computeKeltner, dc: computeDonchian, atr: computeATR,
  rsi: computeRSI, stoch: computeStoch, macd: computeMACD, cci: computeCCI,
  williamsR: computeWilliamsR, momentum: computeMomentum, roc: computeROC,
  adx: computeADX, supertrend: computeSupertrend, ichimoku: computeIchimoku, vwap: computeVWAP,
};

export function computeIndicator(id, bars, settings = {}) {
  const fn = COMPUTE[id];
  if (!fn) throw new Error(`unknown indicator: ${id}`);
  const s = { ...DEFAULT_SETTINGS[id], ...settings };
  const out = fn(bars, s);
  // Guarantee the contract: every output is exactly bars.length long.
  for (const [k, v] of Object.entries(out)) {
    if (v.length !== bars.length) throw new Error(`${id}.${k} length ${v.length} != ${bars.length}`);
  }
  return out;
}

export const INDICATOR_IDS = Object.keys(INDICATORS);
