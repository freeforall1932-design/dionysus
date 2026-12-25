// chart.js — the chart, assembled from open parts plus code we wrote.
//
//   renderer   lightweight-charts (Apache-2.0, vendored)
//   studies    ui/src/indicators.js (published maths)
//   dialog     ui/src/settings.js   (generated from each study's input schema)
//   drawings   ui/src/drawings.js   (our own SVG layer over the chart canvas)
//
// Nothing here is TradingView's code, assets, CSS or fonts. See
// docs/ui-recipe-2026-11-30.md for the layer-by-layer licence map.

import { barsFromKlines, fetchKlines } from "./data.js";
import { INDICATORS, computeIndicator } from "./indicators.js";
import { openSettings, normalizeSettings } from "./settings.js";
import { createDrawingLayer } from "./drawings.js";
import { loadState, saveState, listPresets, savePreset, loadPreset, deletePreset } from "./persist.js";

const { createChart, ColorType, CrosshairMode, LineStyle } = LightweightCharts;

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
  syntheticInterval: null,
  sourceInterval: null,
  main: null,
  mainSeries: null,
  volume: null,
  osc: null,
  drawings: null,
  chartType: "candles",  // candles | hollow | bars | line (U-10)
  indicators: [],   // [{ uid, id, settings, api }]
  hoverT: null,
  seq: 1,
};

const fmt = (v, d = 2) =>
  v === null || v === undefined || Number.isNaN(v)
    ? "–"
    : v.toLocaleString(undefined, { minimumFractionDigits: d, maximumFractionDigits: d });

const digitsFor = (series) => (series.price >= 1000 ? 2 : series.price >= 1 ? 4 : 6);

/** Chart types we can render with the vendored renderer (U-10). */
const CHART_TYPES = ["candles", "hollow", "bars", "line"];

/* ------------------------------------------------------------------ layout */

function buildCharts() {
  const mainEl = document.getElementById("chart");
  const oscEl = document.getElementById("osc");
  mainEl.innerHTML = "";
  oscEl.innerHTML = "";

  state.main = createChart(mainEl, { ...OPTIONS, localization: { priceFormatter: (p) => fmt(p, 2) } });
  state.mainSeries = null;
  state.drawings?.destroy();
  state.drawings = null;
  mountMainSeries();

  state.volume = state.main.addHistogramSeries({
    priceScaleId: "vol", priceFormat: { type: "volume" }, lastValueVisible: false, priceLineVisible: false,
  });
  state.volume.priceScale().applyOptions({ scaleMargins: { top: 0.85, bottom: 0 } });
  state.volume.setData(
    state.bars.map((b) => ({ time: b.time, value: b.volume ?? 0, color: b.close >= b.open ? C.up + "55" : C.down + "55" })),
  );

  state.main.timeScale().fitContent();
  state.main.subscribeCrosshairMove(onHover);

  state.osc = createChart(oscEl, { ...OPTIONS, localization: { priceFormatter: (p) => fmt(p, 2) } });
  state.osc.subscribeCrosshairMove(onHover);
  linkTimeScales(state.main, state.osc);

  // Drawings live above the main canvas and re-project on every viewport change.
  state.drawings = createDrawingLayer({
    container: mainEl,
    chart: state.main,
    series: state.mainSeries,
  });
  state.drawings.setTool(document.querySelector("[data-tool].active")?.dataset.tool ?? "none");
}

/** Create the price series for the current chart type. Swapping type means
 *  creating a new series object; studies re-attach in renderSeries(). */
function mountMainSeries() {
  if (!state.main) return;
  if (state.mainSeries) {
    try { state.main.removeSeries(state.mainSeries); } catch { /* already gone */ }
    state.mainSeries = null;
  }
  const bars = state.bars;
  if (state.chartType === "line") {
    state.mainSeries = state.main.addLineSeries({ color: C.up, lineWidth: 2, lastValueVisible: true });
    state.mainSeries.setData(bars.map((b) => ({ time: b.time, value: b.close })));
  } else if (state.chartType === "bars") {
    state.mainSeries = state.main.addBarSeries({ upColor: C.up, downColor: C.down, thinBars: false });
    state.mainSeries.setData(bars);
  } else {
    state.mainSeries = state.main.addCandlestickSeries({
      upColor: C.up, downColor: C.down, wickUpColor: C.up, wickDownColor: C.down, borderVisible: false,
      // "hollow" is the usual TV look: same colours, hollow up bodies.
      ...(state.chartType === "hollow" ? { borderUpColor: C.up, borderDownColor: C.down } : {}),
    });
    state.mainSeries.setData(bars);
  }
  // Drawings re-project against the series that actually exists now.
  if (state.drawings) state.drawings.setSeries?.(state.mainSeries);
}

function setChartType(type) {
  if (!CHART_TYPES.includes(type) || type === state.chartType) return;
  state.chartType = type;
  mountMainSeries();
  renderSeries();
  document.querySelectorAll("[data-chart-type]").forEach((b) =>
    b.classList.toggle("active", b.dataset.chartType === type));
}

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
const uid = (id) => `${id}#${state.seq++}`;

function addIndicator(id, settings) {
  const def = INDICATORS[id];
  if (!def) return;
  const entry = { uid: uid(id), id, settings: normalizeSettings(def, settings), api: null };
  state.indicators.push(entry);
  renderAll();
  return entry;
}

function removeIndicator(entryUid) {
  const i = state.indicators.findIndex((x) => x.uid === entryUid);
  if (i < 0) return;
  const [entry] = state.indicators.splice(i, 1);
  const chart = entry.api?.chart === "osc" ? state.osc : state.main;
  entry.api?.series.forEach((s) => chart?.removeSeries(s));
  renderAll();
}

function renderSeries() {
  for (const ind of state.indicators) {
    const chart = ind.api?.chart === "osc" ? state.osc : state.main;
    ind.api?.series.forEach((s) => chart?.removeSeries(s));
    ind.api = null;
  }

  const wantOsc = state.indicators.some((i) => paneOf(i.id) === "separate");
  document.getElementById("osc").hidden = !wantOsc;
  document.querySelector(".workspace").classList.toggle("has-osc", wantOsc);

  for (const ind of state.indicators) {
    const def = INDICATORS[ind.id];
    const out = computeIndicator(ind.id, state.bars, ind.settings);
    const target = def.pane === "separate" ? "osc" : "main";
    const chart = target === "osc" ? state.osc : state.main;
    if (!chart) continue;
    const series = [];

    for (const plot of def.plots) {
      let s;
      if (plot.style === "histogram") {
        s = chart.addHistogramSeries({ priceLineVisible: false, lastValueVisible: false });
        s.setData(
          state.bars.map((b, i) => (out[plot.id][i] === null ? null : {
            time: b.time, value: out[plot.id][i],
            color: out[plot.id][i] >= 0 ? C.up + "aa" : C.down + "aa",
          })).filter(Boolean),
        );
      } else {
        s = chart.addLineSeries({
          color: plot.color, lineWidth: plot.width ?? 1,
          lineStyle: plot.dashed ? LineStyle.Dashed : LineStyle.Solid,
          priceLineVisible: false, lastValueVisible: plot.lastValue !== false,
        });
        s.setData(
          state.bars.map((b, i) => (out[plot.id][i] === null ? null : { time: b.time, value: out[plot.id][i] })).filter(Boolean),
        );
      }
      series.push(s);
    }

    // Supertrend flips direction: recolour the line per segment so up/down reads
    // at a glance, without drawing a second series.
    if (ind.id === "supertrend" && series[0]) {
      series[0].setData(
        state.bars.map((b, i) => {
          const v = out.supertrend[i];
          if (v === null) return null;
          return { time: b.time, value: v, color: out.direction[i] === 1 ? C.up : C.down };
        }).filter(Boolean),
      );
      series[0].applyOptions({ color: C.up });
    }

    if (def.levels && series.length) {
      for (const lv of def.levels) {
        series[0].createPriceLine({
          price: lv, color: C.border, lineWidth: 1, lineStyle: LineStyle.Dotted,
          axisLabelVisible: true, title: String(lv),
        });
      }
    }

    ind.api = { series, chart: target, out };
  }

  if (wantOsc && state.osc) {
    const first = state.indicators.find((i) => paneOf(i.id) === "separate");
    const range = INDICATORS[first.id].range;
    if (range) {
      state.osc.priceScale("right").applyOptions({
        autoScale: false,
        scaleMargins: { top: 0.08, bottom: 0.08 },
      });
      // Pin the pane's scale to the indicator's natural range.
      const anchor = state.osc.addLineSeries({ color: "transparent", lineWidth: 1, priceLineVisible: false, lastValueVisible: false, crosshairMarkerVisible: false });
      anchor.setData(state.bars.map((b) => ({ time: b.time, value: range[0] })));
      const anchor2 = state.osc.addLineSeries({ color: "transparent", lineWidth: 1, priceLineVisible: false, lastValueVisible: false, crosshairMarkerVisible: false });
      anchor2.setData(state.bars.map((b) => ({ time: b.time, value: range[1] })));
      first.api.series.push(anchor, anchor2);
    }
    const r = state.main.timeScale().getVisibleLogicalRange();
    if (r) state.osc.timeScale().setVisibleLogicalRange(r);
  }
}

/** Set by wire(); kept as a plain hook so renderAll() never touches globals. */
let persistHook = () => {};

function renderAll() {
  renderSeries();
  renderToolbar();
  renderLegend();
  persistHook();
}

/* ------------------------------------------------------------------- chrome */

function setOptions(select, values, selected) {
  select.replaceChildren();
  for (const value of values) {
    const option = document.createElement("option");
    option.value = value;
    option.textContent = value;
    option.selected = value === selected;
    select.append(option);
  }
}

function element(tag, className, text) {
  const node = document.createElement(tag);
  if (className) node.className = className;
  if (text !== undefined) node.textContent = text;
  return node;
}

function refreshPresets(selected) {
  const sel = document.getElementById("presets");
  if (!sel) return;
  const names = listPresets();
  if (!names.length) {
    setOptions(sel, [""], null);
    sel.options[0].textContent = "(no presets)";
    return;
  }
  setOptions(sel, names, selected);
}

function renderToolbar() {
  setOptions(document.getElementById("symbol"), ["BTCUSDT", "ETHUSDT", "SOLUSDT"], state.symbol);
  setOptions(document.getElementById("interval"), ["1m", "5m", "15m", "1h", "4h", "1d"], state.interval);

  const pick = document.getElementById("add-indicator");
  const grouped = {};
  for (const [id, d] of Object.entries(INDICATORS)) (grouped[d.category] ??= []).push([id, d]);
  pick.replaceChildren();
  for (const [cat, items] of Object.entries(grouped)) {
    const group = document.createElement("optgroup");
    group.label = cat;
    for (const [id, d] of items) {
      const option = document.createElement("option");
      option.value = id;
      option.textContent = d.label;
      group.append(option);
    }
    pick.append(group);
  }

  const chips = document.getElementById("active");
  chips.replaceChildren();
  for (const i of state.indicators) {
    const def = INDICATORS[i.id];
    if (!def) continue;
    const chip = element("span", "chip");
    chip.dataset.uid = String(i.uid);
    chip.title = `${def.full} — click to edit settings`;
    chip.append(document.createTextNode(def.label));
    const remove = element("button", "", "×");
    remove.dataset.remove = String(i.uid);
    remove.title = "remove";
    chip.append(remove);
    chips.append(chip);
  }
  chips.querySelectorAll(".chip").forEach((c) =>
    c.addEventListener("click", (e) => {
      if (e.target.closest("[data-remove]")) return;
      const entry = state.indicators.find((x) => String(x.uid) === c.dataset.uid);
      if (!entry) return;
      openSettings({
        def: INDICATORS[entry.id],
        settings: entry.settings,
        onApply: (next) => { entry.settings = next; renderAll(); },
        onRemove: () => removeIndicator(entry.uid),
      });
    }));
  chips.querySelectorAll("[data-remove]").forEach((b) =>
    b.addEventListener("click", (e) => { e.stopPropagation(); removeIndicator(b.dataset.remove); }));
}

function renderLegend() {
  const el = document.getElementById("legend");
  const t = state.hoverT;
  const bar = t === null || t === undefined
    ? state.bars[state.bars.length - 1]
    : state.bars.find((b) => b.time === t) ?? state.bars[state.bars.length - 1];
  el.replaceChildren();
  if (!bar) return;

  const head = element("div", "row head");
  const identity = element("span", "", `${state.symbol} · ${state.interval}`);
  if (state.synthetic) identity.append(element("em", "syn", " SYNTH"));
  const values = element("span");
  values.append(document.createTextNode(`O ${fmt(bar.open)} H ${fmt(bar.high)} L ${fmt(bar.low)} C `));
  values.append(element("b", bar.close >= bar.open ? "up" : "down", fmt(bar.close)));
  head.append(identity, values);
  el.append(head);

  const idx = state.bars.indexOf(bar);
  for (const ind of state.indicators) {
    const def = INDICATORS[ind.id];
    if (!def) continue;
    const row = element("div", "row");
    const name = element("span", "name", `${def.label} `);
    const args = Object.entries(ind.settings).map(([k, v]) => `${k}=${v}`).join(",");
    name.append(element("em", "", args));
    row.append(name);
    for (const p of def.plots) {
      const plot = element("span", "plot", `${p.label} ${fmt(ind.api?.out?.[p.id]?.[idx], 2)}`);
      plot.style.color = p.color;
      row.append(plot, document.createTextNode(" "));
    }
    el.append(row);
  }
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
    state.syntheticInterval = res.syntheticInterval || (state.synthetic ? "1h" : null);
    state.sourceInterval = res.sourceInterval || null;
    state.bars = barsFromKlines(res.klines);
    state.main?.remove();
    state.osc?.remove();
    buildCharts();
    renderSeries();
    renderLegend();
    const dataNote = state.synthetic
      ? state.sourceInterval && state.sourceInterval !== state.interval
        ? ` · SYNTHETIC ${state.sourceInterval} fixture values re-timed to ${state.interval} — not a quote`
        : ` · SYNTHETIC ${state.syntheticInterval || state.interval} fixture — not a quote`
      : " · live Binance";
    setStatus(`${state.bars.length} bars · ${state.symbol} ${state.interval}${dataNote}`, state.synthetic);
  } catch (err) {
    setStatus(`data error: ${err.message}`, true);
  }
}

function wire() {
  document.getElementById("symbol").addEventListener("change", (e) => { state.symbol = e.target.value; load(); });
  document.getElementById("interval").addEventListener("change", (e) => { state.interval = e.target.value; load(); });
  document.getElementById("add-btn").addEventListener("click", () => addIndicator(document.getElementById("add-indicator").value));

  // drawing toolbar: radio-like buttons
  document.querySelectorAll("[data-tool]").forEach((btn) => {
    btn.addEventListener("click", () => {
      const next = state.drawings?.tool === btn.dataset.tool ? "none" : btn.dataset.tool;
      document.querySelectorAll("[data-tool]").forEach((b) => b.classList.toggle("active", b.dataset.tool === next));
      state.drawings?.setTool(next);
    });
  });
  document.getElementById("clear-drawings")?.addEventListener("click", () => state.drawings?.clear());

  document.querySelectorAll("[data-chart-type]").forEach((b) =>
    b.addEventListener("click", () => setChartType(b.dataset.chartType)));

  // Presets (U-6) and persistence (U-7)
  document.getElementById("preset-save")?.addEventListener("click", () => {
    const name = globalThis.prompt?.("Preset name", `layout ${new Date().toISOString().slice(0, 10)}`);
    if (!name) return;
    if (savePreset(name, state.indicators)) refreshPresets(name);
  });
  document.getElementById("preset-delete")?.addEventListener("click", () => {
    const sel = document.getElementById("presets");
    if (!sel?.value) return;
    deletePreset(sel.value);
    refreshPresets();
  });
  document.getElementById("presets")?.addEventListener("change", (e) => {
    const studies = loadPreset(e.target.value);
    if (!studies) return;
    state.indicators = [];
    for (const st of studies) if (INDICATORS[st.id]) addIndicator(st.id, st.settings);
  });

  // Persist on every meaningful change, debounced.
  let t = null;
  const persist = () => {
    clearTimeout(t);
    t = setTimeout(() => saveState({ symbol: state.symbol, interval: state.interval, studies: state.indicators }), 400);
  };
  persistHook = persist;
  setInterval(persist, 5000);   // cheap safety net for drawings/settings edits
}

(async function boot() {
  wire();

  // Restore what was on the chart last time, if anything.
  const saved = loadState();
  if (saved.last) {
    state.symbol = saved.last.symbol ?? state.symbol;
    state.interval = saved.last.interval ?? state.interval;
  }

  await load();

  if (saved.studies.length) {
    for (const st of saved.studies) {
      if (INDICATORS[st.id]) addIndicator(st.id, st.settings);
    }
  } else {
    addIndicator("ema");
    addIndicator("rsi");
  }
  refreshPresets();
})();
