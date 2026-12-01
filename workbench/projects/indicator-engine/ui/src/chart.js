// chart.js — the TV *feel*, assembled from open parts.
//
// Renderer: TradingView's own lightweight-charts (Apache-2.0, vendored in
// ui/vendor/). It is the same library their public widget uses for candles,
// panes, axes, crosshair and price-scale behaviour — which is why this feels
// like a trading terminal: the interaction model is theirs, not a re-creation.
//
// Ours: the layout (toolbar, legend, status bar), the oscillator pane wiring, and
// the indicator maths. See docs/ui-recipe-2026-11-30.md for the layer split.

import { barsFromKlines, fetchKlines } from "./data.js";
import { INDICATORS, computeIndicator } from "./indicators.js";

const { createChart, ColorType, CrosshairMode, LineStyle } = LightweightCharts;

// Our palette, not a copy of theirs. Same five values drive everything.
const C = {
  bg: "#131722", panel: "#1a1e29", grid: "#1e222d", border: "#2a2e39",
  text: "#d1d4dc", up: "#26a69a", down: "#ef5350", accent: "#f0b90b",
};

const OPTIONS = {
  autoSize: true,
  layout: { background: { type: ColorType.Solid, color: C.bg }, textColor: C.text, fontSize: 12 },
  grid: { vertLines: { color: C.grid }, horzLines: { color: C.grid } },
  crosshair: {
    mode: CrosshairMode.Normal,
    vertLine: { color: "#758696", style: LineStyle.Dashed, labelBackgroundColor: C.panel },
    horzLine: { color: "#758696", style: LineStyle.Dashed, labelBackgroundColor: C.panel },
  },
  rightPriceScale: { borderColor: C.border },
  timeScale: { borderColor: C.border, timeVisible: true, secondsVisible: false },
};

const state = {
  symbol: "BTCUSDT",
  interval: "1h",
  bars: [],
  synthetic: false,
  main: null,        // chart
  mainSeries: null,  // candlesticks
  volume: null,
  osc: null,         // chart
  oscSeries: [],     // oscillator series
  indicators: [],    // [{ id, settings, api }]
  hoverT: null,
};

const fmt = (v, d = 2) =>
  v === null || v === undefined || Number.isNaN(v)
    ? "–"
    : v.toLocaleString(undefined, { minimumFractionDigits: d, maximumFractionDigits: d });

/* ------------------------------------------------------------------ layout */

function buildCharts() {
  document.getElementById("chart").innerHTML = "";
  document.getElementById("osc").innerHTML = "";

  state.main = createChart(document.getElementById("chart"), {
    ...OPTIONS,
    localization: { priceFormatter: (p) => fmt(p, 2) },
  });
  state.mainSeries = state.main.addCandlestickSeries({
    upColor: C.up, downColor: C.down, wickUpColor: C.up, wickDownColor: C.down, borderVisible: false,
  });
  state.mainSeries.setData(state.bars);

  // Volume rides the bottom 15% of the main pane on its own price scale id.
  state.volume = state.main.addHistogramSeries({
    priceScaleId: "vol", priceFormat: { type: "volume" },
    lastValueVisible: false, priceLineVisible: false,
  });
  state.volume.priceScale().applyOptions({ scaleMargins: { top: 0.85, bottom: 0 } });
  state.volume.setData(
    state.bars.map((b) => ({ time: b.time, value: b.volume ?? 0, color: b.close >= b.open ? C.up + "55" : C.down + "55" })),
  );

  state.main.timeScale().fitContent();
  state.main.subscribeCrosshairMove(onHover);

  // Oscillator pane: a second chart with its own price scale and a 0–100 range.
  state.osc = createChart(document.getElementById("osc"), {
    ...OPTIONS,
    localization: { priceFormatter: (p) => fmt(p, 2) },
  });
  state.osc.subscribeCrosshairMove(onHover);
  linkTimeScales(state.main, state.osc);
}

/** Two-way time-scale sync. Guarded so the mirrors don't bounce forever. */
function linkTimeScales(a, b) {
  let syncing = false;
  for (const [from, to] of [[a, b], [b, a]]) {
    from.timeScale().subscribeVisibleLogicalRangeChange((range) => {
      if (!range || syncing) return;
      syncing = true;
      to.timeScale().setVisibleLogicalRange(range);
      syncing = false;
    });
  }
}

function onHover(param) {
  state.hoverT = param?.time ?? null;
  renderLegend();
}

/* -------------------------------------------------------------- indicators */

const paneOf = (id) => INDICATORS[id].pane;

function hasOscillator() {
  return state.indicators.some((i) => paneOf(i.id) === "separate");
}

function addIndicator(id, settings) {
  const def = INDICATORS[id];
  if (!def) return;
  state.indicators.push({ id, settings: { ...def.defaults, ...(settings ?? {}) }, api: null });
  renderAll();
}

function removeIndicator(id) {
  const i = state.indicators.findIndex((x) => x.id === id);
  if (i < 0) return;
  const [entry] = state.indicators.splice(i, 1);
  entry.api?.series.forEach((s) => (entry.api.chart === "osc" ? state.osc : state.main).removeSeries(s));
  renderAll();
}

/** Create every series for every indicator from scratch — idempotent and simple. */
function renderSeries() {
  for (const ind of state.indicators) {
    ind.api?.series.forEach((s) => (ind.api.chart === "osc" ? state.osc : state.main).removeSeries(s));
    ind.api = null;
  }
  // Tear the oscillator pane down when nothing needs it.
  const wantOsc = hasOscillator();
  document.getElementById("osc").hidden = !wantOsc;
  document.querySelector(".workspace").classList.toggle("has-osc", wantOsc);

  for (const ind of state.indicators) {
    const def = INDICATORS[ind.id];
    const out = computeIndicator(ind.id, state.bars, ind.settings);
    const target = def.pane === "separate" ? "osc" : "main";
    const chart = target === "osc" ? state.osc : state.main;
    const series = [];
    for (const plot of def.plots) {
      let s;
      if (plot.style === "histogram") {
        s = chart.addHistogramSeries({
          color: plot.color, priceLineVisible: false, lastValueVisible: false,
          priceScaleId: target === "osc" ? "right" : "right",
        });
        s.setData(
          state.bars
            .map((b, i) => (out[plot.id][i] === null ? null : {
              time: b.time,
              value: out[plot.id][i],
              color: out[plot.id][i] >= 0 ? C.up + "aa" : C.down + "aa",
            }))
            .filter(Boolean),
        );
      } else {
        s = chart.addLineSeries({
          color: plot.color,
          lineWidth: plot.width ?? 1,
          lineStyle: plot.dashed ? LineStyle.Dashed : LineStyle.Solid,
          priceLineVisible: false,
          lastValueVisible: plot.lastValue !== false,
        });
        s.setData(
          state.bars
            .map((b, i) => (out[plot.id][i] === null ? null : { time: b.time, value: out[plot.id][i] }))
            .filter(Boolean),
        );
      }
      series.push(s);
    }
    // Reference levels (RSI 30/70, MACD 0) as price lines on the first series.
    if (def.levels && series.length) {
      for (const lv of def.levels) {
        series[0].createPriceLine({ price: lv, color: C.border, lineWidth: 1, lineStyle: LineStyle.Dotted, axisLabelVisible: true, title: String(lv) });
      }
    }
    ind.api = { series, chart: target, out };
  }

  if (wantOsc && state.osc) {
    const oscInds = state.indicators.filter((i) => paneOf(i.id) === "separate");
    const ref = oscInds[0];
    state.osc.priceScale("right").applyOptions(
      ref?.id === "rsi" ? { autoScale: false, scaleMargins: { top: 0.05, bottom: 0.05 } } : {},
    );
    state.osc.timeScale().setVisibleLogicalRange(state.main.timeScale().getVisibleLogicalRange());
  }
}

function renderAll() {
  renderSeries();
  renderToolbar();
  renderLegend();
}

/* ------------------------------------------------------------------- chrome */

function renderToolbar() {
  const sym = document.getElementById("symbol");
  sym.innerHTML = ["BTCUSDT", "ETHUSDT", "SOLUSDT"].map((s) => `<option ${s === state.symbol ? "selected" : ""}>${s}</option>`).join("");
  const iv = document.getElementById("interval");
  iv.innerHTML = ["1m", "5m", "15m", "1h", "4h", "1d"].map((s) => `<option ${s === state.interval ? "selected" : ""}>${s}</option>`).join("");

  const pick = document.getElementById("add-indicator");
  const active = new Set(state.indicators.map((i) => i.id));
  pick.innerHTML = Object.entries(INDICATORS)
    .map(([id, d]) => `<option value="${id}" ${active.has(id) ? "disabled" : ""}>${d.label}</option>`)
    .join("");

  const chips = document.getElementById("active");
  chips.innerHTML = state.indicators
    .map((i) => `<span class="chip">${INDICATORS[i.id].label}<button data-remove="${i.id}" title="remove">×</button></span>`)
    .join("");
  chips.querySelectorAll("button[data-remove]").forEach((b) => b.addEventListener("click", () => removeIndicator(b.dataset.remove)));
}

function renderLegend() {
  const el = document.getElementById("legend");
  const t = state.hoverT;
  const bar =
    t === null || t === undefined
      ? state.bars[state.bars.length - 1]
      : state.bars.find((b) => b.time === t) ?? state.bars[state.bars.length - 1];
  if (!bar) { el.innerHTML = ""; return; }

  const tag = state.synthetic ? ' <em class="syn">SYNTH</em>' : "";
  const rows = [
    `<div class="row head"><span>${state.symbol} · ${state.interval}${tag}</span>` +
      `<span>O ${fmt(bar.open)} H ${fmt(bar.high)} L ${fmt(bar.low)} ` +
      `C <b class="${bar.close >= bar.open ? "up" : "down"}">${fmt(bar.close)}</b></span></div>`,
  ];
  const idx = state.bars.indexOf(bar);
  for (const ind of state.indicators) {
    const def = INDICATORS[ind.id];
    const plots = def.plots
      .map((p) => {
        const v = ind.api?.out?.[p.id]?.[idx];
        return `<span class="plot" style="color:${p.color}">${p.label} ${fmt(v, p.digits ?? 2)}</span>`;
      })
      .join(" ");
    const args = Object.entries(ind.settings).map(([k, v]) => `${k}=${v}`).join(", ");
    rows.push(`<div class="row ${def.pane === "separate" ? "osc" : ""}"><span class="name">${def.label} <em>(${args})</em></span>${plots}</div>`);
  }
  el.innerHTML = rows.join("");
}

function setStatus(msg, bad = false) {
  const el = document.getElementById("status");
  el.textContent = msg;
  el.className = bad ? "status bad" : "status";
}

/* -------------------------------------------------------------------- boot */

async function load() {
  setStatus("loading bars…");
  try {
    const res = await fetchKlines(state.symbol, state.interval, 500);
    state.synthetic = res.synthetic === true;
    state.bars = barsFromKlines(res.klines);
    state.main?.remove();
    state.osc?.remove();
    buildCharts();
    renderSeries();
    renderLegend();
    setStatus(
      `${state.bars.length} bars · ${state.symbol} ${state.interval}` +
        (state.synthetic
          ? " · SYNTHETIC fixture (this sandbox cannot reach an exchange) — not a quote"
          : " · live Binance"),
      state.synthetic,
    );
  } catch (err) {
    setStatus(`data error: ${err.message}`, true);
  }
}

function wire() {
  document.getElementById("symbol").addEventListener("change", (e) => { state.symbol = e.target.value; load(); });
  document.getElementById("interval").addEventListener("change", (e) => { state.interval = e.target.value; load(); });
  document.getElementById("add-btn").addEventListener("click", () => {
    addIndicator(document.getElementById("add-indicator").value);
  });
}

(async function boot() {
  wire();
  await load();
  addIndicator("ema");
  addIndicator("rsi");
})();
