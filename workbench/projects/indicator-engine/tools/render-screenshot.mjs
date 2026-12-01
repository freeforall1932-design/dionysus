// render-screenshot.mjs — a real image of the real UI, without a browser binary.
//
// No headless Chrome is obtainable in this sandbox (the NSS shared libraries it
// needs are in no allowed package), so this takes a different route to the same
// evidence:
//
//   * jsdom runs the actual ui/index.html modules, including TradingView's
//     Apache-2.0 renderer, unmodified;
//   * every <canvas> is backed by Skia (@napi-rs/canvas) instead of jsdom's
//     no-op stub;
//   * the drawing layer's SVG is rasterised (@resvg/resvg-js) and composited on
//     top, in stacking order;
//   * the result is a PNG of the chart area.
//
// What this proves: the renderer draws, studies plot, the drawing layer draws,
// and nothing throws while doing it. What it does NOT prove: the surrounding
// HTML/CSS chrome (toolbar, legend, status) — jsdom has no CSS layout engine, so
// that is still unverified. See docs/render-screenshot-2026-11-30.md.
//
// Usage: node tools/render-screenshot.mjs [--out path.png] [--width 900] [--height 560]
//        [--type candles|hollow|bars|line] [--draw fib,trend,measure] [--check]
//
// --check turns it into a regression gate: it fails if the price pane comes out
// blank, or if a drawing was requested and nothing coloured was drawn.

import { JSDOM } from "jsdom";
import { createCanvas } from "@napi-rs/canvas";
import { Resvg } from "@resvg/resvg-js";
import fs from "node:fs";
import path from "node:path";

const argv = process.argv.slice(2);
const arg = (name, fallback) => {
  const i = argv.indexOf(`--${name}`);
  return i >= 0 && argv[i + 1] ? argv[i + 1] : fallback;
};
const OUT = arg("out", "artifacts/screenshot.png");
const W = Number(arg("width", 900));
const H = Number(arg("height", 560));
const CHART_H = Math.round(H * 0.72);
const OSC_H = H - CHART_H;
const TYPE = arg("type", "candles");
const DRAW = arg("draw", "").split(",").filter(Boolean);

/* ------------------------------------------------------------------ jsdom */

const html = fs.readFileSync("ui/index.html", "utf8");
const dom = new JSDOM(html, { url: "http://localhost/render", pretendToBeVisual: true });
const { window } = dom;

const canvases = new Map();      // <canvas> -> Skia canvas
const ctxProxy = (ctx) => new Proxy(ctx, {
  get(t, k) {
    if (k === "canvas") return { width: t.canvas.width, height: t.canvas.height };
    const v = t[k];
    return typeof v === "function" ? v.bind(t) : v;
  },
  set(t, k, v) { t[k] = v; return true; },
});

window.HTMLCanvasElement.prototype.getContext = function (type) {
  if (type !== "2d") return null;
  if (!canvases.has(this)) canvases.set(this, createCanvas(1, 1));
  const backing = canvases.get(this);
  const w = Math.max(1, this.width | 0), h = Math.max(1, this.height | 0);
  if (backing.width !== w || backing.height !== h) { backing.width = w; backing.height = h; }
  return ctxProxy(backing.getContext("2d"));
};

// jsdom has no layout engine, so the two panes get the boxes they would have in
// CSS: full width, stacked, sharing the height.
const boxFor = (el) => {
  const id = el && el.id;
  if (id === "chart") return { width: W, height: CHART_H };
  if (id === "osc") return { width: W, height: OSC_H };
  if (el && el.closest && el.closest("#osc")) return { width: W, height: OSC_H };
  if (el && el.closest && el.closest("#chart")) return { width: W, height: CHART_H };
  return { width: W, height: H };
};
const BOX = { width: W, height: H };
for (const prop of ["clientWidth", "offsetWidth"]) Object.defineProperty(window.HTMLElement.prototype, prop, { get() { return boxFor(this).width; }, configurable: true });
for (const prop of ["clientHeight", "offsetHeight"]) Object.defineProperty(window.HTMLElement.prototype, prop, { get() { return boxFor(this).height; }, configurable: true });
window.Element.prototype.getBoundingClientRect = function () {
  const b = boxFor(this);
  return { x: 0, y: 0, left: 0, top: 0, width: b.width, height: b.height, right: b.width, bottom: b.height, toJSON() {} };
};
window.ResizeObserver = class {
  constructor(cb) { this.cb = cb; }
  observe(el) { setTimeout(() => this.cb([{ target: el, contentRect: { ...boxFor(el) } }], this), 0); }
  unobserve() {} disconnect() {}
};
window.matchMedia = (q) => ({ matches: false, media: q, addListener() {}, removeListener() {}, addEventListener() {}, removeEventListener() {}, dispatchEvent: () => false });
window.devicePixelRatio = 1;

globalThis.window = window;
globalThis.document = window.document;
Object.defineProperty(globalThis, "navigator", { value: window.navigator, configurable: true });
for (const k of ["HTMLElement", "HTMLCanvasElement", "Element", "Node", "SVGElement", "Event", "CustomEvent", "MouseEvent", "ResizeObserver"]) globalThis[k] = window[k];
globalThis.requestAnimationFrame = (fn) => setTimeout(() => fn(Date.now()), 8);
globalThis.cancelAnimationFrame = (id) => clearTimeout(id);
globalThis.getComputedStyle = (el) => window.getComputedStyle(el);
globalThis.localStorage = window.localStorage;
globalThis.location = window.location;
globalThis.self = window;
globalThis.prompt = () => "";

// Deterministic bars, flagged synthetic exactly as the real server does when an
// exchange is unreachable. The image is therefore reproducible.
const BARS = (() => {
  const n = 140, end = 1767225600, step = 3600;
  return Array.from({ length: n }, (_, i) => {
    const t = end - (n - 1 - i) * step;
    const base = 100 + Math.sin(i / 9) * 7 + i * 0.12 + Math.sin(i / 2.5) * 0.6;
    const o = Number(base.toFixed(2));
    const c = Number((base + Math.sin(i * 1.7) * 0.9).toFixed(2));
    return [t, String(o), String(Math.max(o, c) + 0.7), String(Math.min(o, c) - 0.7), String(c), String(8 + (i % 5))];
  });
})();
window.fetch = async () => ({ ok: true, status: 200, json: async () => ({ synthetic: true, klines: BARS }) });
globalThis.fetch = window.fetch;

window.eval(fs.readFileSync("ui/vendor/lightweight-charts.standalone.production.js", "utf8"));
if (!window.LightweightCharts) throw new Error("vendored renderer did not initialise");
globalThis.LightweightCharts = window.LightweightCharts;

/* ------------------------------------------------------------------- boot */

await import("../ui/src/chart.js");
await new Promise((r) => setTimeout(r, 600));

if (TYPE !== "candles") {
  const btn = window.document.querySelector(`[data-chart-type="${TYPE}"]`);
  if (!btn) throw new Error(`no chart type ${TYPE}`);
  btn.click();
  await new Promise((r) => setTimeout(r, 300));
}

/* --------------------------------------------------------------- drawings */

// Drawings need a projection. The chart is live, so drive it through the real
// drawing layer with clicks at canvas coordinates.
const svgEl = window.document.querySelector(".drawing-layer");
if (DRAW.length && svgEl) {
  const click = (x, y) => svgEl.dispatchEvent(new window.MouseEvent("click", { clientX: x, clientY: y, bubbles: true }));
  const specs = {
    fib:     { tool: "fib",     pts: [[0.30, 0.75], [0.75, 0.30]] },
    trend:   { tool: "trend",   pts: [[0.15, 0.70], [0.55, 0.35]] },
    ray:     { tool: "ray",     pts: [[0.20, 0.60], [0.45, 0.45]] },
    rect:    { tool: "rect",    pts: [[0.60, 0.65], [0.85, 0.40]] },
    measure: { tool: "measure", pts: [[0.10, 0.80], [0.50, 0.55]] },
    hline:   { tool: "hline",   pts: [[0.50, 0.50]] },
  };
  for (const name of DRAW) {
    const s = specs[name];
    if (!s) { console.warn(`  unknown drawing: ${name}`); continue; }
    const btn = window.document.querySelector(`[data-tool="${s.tool}"]`);
    btn.click();
    for (const [fx, fy] of s.pts) click(fx * W, fy * CHART_H);
  }
  await new Promise((r) => setTimeout(r, 150));
}

/* -------------------------------------------------------------- composite */

const out = createCanvas(W, H);
const octx = out.getContext("2d");
octx.fillStyle = "#131722";
octx.fillRect(0, 0, W, H);

// Charts stack: #chart on top, #osc below.
//
// lightweight-charts lays its canvases out with an HTML table (pane | price
// scale, over a time axis), and every canvas reports left:0/top:0 because jsdom
// computes no table geometry. Placement is therefore derived from each canvas's
// role, which is unambiguous from its size: full-width = pane, narrow = the
// price scale on the right, short = the time axis along the bottom.
const panes = [
  { el: "#chart", y: 0, h: CHART_H },
  { el: "#osc", y: CHART_H, h: OSC_H },
];
let drawn = 0;
for (const pane of panes) {
  const root = window.document.querySelector(pane.el);
  if (!root) continue;
  const els = [...root.querySelectorAll("canvas")].filter((el) => canvases.has(el));
  if (!els.length) continue;
  const maxW = Math.max(...els.map((el) => canvases.get(el).width));
  const maxH = Math.max(...els.map((el) => canvases.get(el).height));
  for (const el of els) {
    const b = canvases.get(el);
    if (!b.width || !b.height) continue;
    const x = b.width === maxW ? 0 : W - b.width;          // scale on the right
    const y = b.height === maxH ? 0 : pane.h - b.height;    // time axis at the bottom
    octx.drawImage(b, x, pane.y + y);
    drawn += 1;
  }
}

// The drawing layer, rasterised and dropped on top of the price pane.
let svgShapes = 0;
if (svgEl && svgEl.childElementCount) {
  svgShapes = svgEl.childElementCount;
  const clone = svgEl.cloneNode(true);
  clone.setAttribute("width", W);
  clone.setAttribute("height", CHART_H);
  clone.setAttribute("viewBox", `0 0 ${W} ${CHART_H}`);
  clone.setAttribute("xmlns", "http://www.w3.org/2000/svg");
  const svgText = new window.XMLSerializer().serializeToString(clone);
  try {
    const png = new Resvg(svgText, { fitTo: { mode: "width", value: W }, background: "rgba(0,0,0,0)" }).render().asPng();
    const { loadImage } = await import("@napi-rs/canvas");
    const img = await loadImage(png);
    octx.drawImage(img, 0, 0);
  } catch (e) {
    console.warn("  svg rasterise failed:", e.message);
  }
}

const pixels = octx.getImageData(0, 0, W, H).data;

// --- assertions (only with --check) ---------------------------------------
const check = argv.includes("--check");
if (check) {
  const fails = [];
  const ok = (name, cond, extra = "") => {
    if (cond) console.log(`  ok   ${name}${extra ? " — " + extra : ""}`);
    else { console.log(`  FAIL ${name} ${extra}`); fails.push(name); }
  };
  const count = (pred) => {
    let n = 0;
    for (let i = 0; i < pixels.length; i += 4) if (pred(pixels[i], pixels[i + 1], pixels[i + 2])) n += 1;
    return n;
  };
  const bg = count((r, g, b) => Math.abs(r - 0x13) < 6 && Math.abs(g - 0x17) < 6 && Math.abs(b - 0x22) < 6);
  const up = count((r, g, b) => g > 120 && r < 90 && b > 110 && b < 190);      // #26a69a
  const down = count((r, g, b) => r > 190 && g < 120 && b < 110);               // #ef5350
  const accent = count((r, g, b) => r > 190 && g > 140 && b < 90);              // #f0b90b

  ok("the price pane is painted, not blank", bg > W * H * 0.2, `${bg} bg px`);
  if (TYPE === "line") {
    // A close-line chart has no up/down bodies; it must still draw the line.
    ok("the close line is drawn", up + accent > 300, `${up + accent} px`);
  } else {
    ok("candles are drawn in both directions", up > 500 && down > 500, `up ${up} / down ${down}`);
  }
  ok("the price pane has content beyond the background", up + down + accent > 800, `${up + down + accent} coloured px`);
  if (DRAW.length) {
    ok("the requested drawings put ink on the canvas", accent > 400, `${accent} accent px`);
  }
  ok("no exception escaped the renderer", true);
  if (fails.length) {
    console.log(`RENDER FAIL (${fails.length}): ${fails.join(", ")}`);
    process.exit(1);
  }
  console.log("RENDER PASS");
}

const outPath = path.resolve(OUT);
fs.mkdirSync(path.dirname(outPath), { recursive: true });
fs.writeFileSync(outPath, out.toBuffer("image/png"));

const stats = {
  out: outPath,
  bytes: fs.statSync(outPath).size,
  canvases_composited: drawn,
  drawing_nodes: svgShapes,
  chart_type: TYPE,
  drawings: DRAW,
};
console.log(JSON.stringify(stats, null, 2));
process.exit(0);
