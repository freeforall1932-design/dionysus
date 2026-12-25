// Boot ui/index.html's modules inside jsdom. The renderer needs canvas, which
// jsdom does not have, so we stub getContext and check the parts we own:
// toolbar wiring, persistence restore, presets, chart-type swap, drawings.
import { JSDOM } from "jsdom";
import fs from "node:fs";

const html = fs.readFileSync("ui/index.html", "utf8");
const dom = new JSDOM(html, { url: "http://localhost:4180/", pretendToBeVisual: true });
const { window } = dom;

// stub canvas 2d context minimally — lightweight-charts measures text and draws
const ctx = new Proxy({}, {
  get: (_, k) => {
    if (k === "measureText") return () => ({ width: 10, actualBoundingBoxAscent: 8, actualBoundingBoxDescent: 2 });
    if (k === "createLinearGradient") return () => ({ addColorStop() {} });
    if (k === "getImageData") return () => ({ data: new Uint8ClampedArray(4) });
    if (k === "canvas") return { width: 800, height: 400 };
    return () => ({});
  },
  set: () => true,
});
window.HTMLCanvasElement.prototype.getContext = () => ctx;
window.ResizeObserver = class { observe(){} unobserve(){} disconnect(){} };
window.devicePixelRatio = 1;
// jsdom has no matchMedia, and lightweight-charts probes it for reduced motion.
window.matchMedia = (q) => ({
  matches: false, media: q, onchange: null,
  addListener() {}, removeListener() {},
  addEventListener() {}, removeEventListener() {}, dispatchEvent: () => false,
});
Object.defineProperty(window.HTMLElement.prototype, "clientWidth", { get: () => 800, configurable: true });
Object.defineProperty(window.HTMLElement.prototype, "clientHeight", { get: () => 400, configurable: true });
window.URL.createObjectURL = () => "blob:x";

globalThis.window = window;
globalThis.document = window.document;
try { Object.defineProperty(globalThis, "navigator", { value: window.navigator, configurable: true }); } catch {}
// Copy classes as-is (binding a constructor breaks instanceof inside jsdom);
// only genuine standalone helpers are bound.
for (const k of ["HTMLElement","HTMLCanvasElement","Element","Node","SVGElement","Event","CustomEvent","MouseEvent","ResizeObserver","DOMRect"]) {
  if (window[k] !== undefined) globalThis[k] = window[k];
}
globalThis.requestAnimationFrame = (fn) => window.requestAnimationFrame(fn);
globalThis.cancelAnimationFrame = (id) => window.cancelAnimationFrame(id);
globalThis.getComputedStyle = (el) => window.getComputedStyle(el);
globalThis.localStorage = window.localStorage;
globalThis.location = window.location;
globalThis.self = window;

// The page fetches bars on boot. jsdom's fetch would need a real server, so
// serve a deterministic synthetic series instead — this checks the wiring, and
// the synthetic flag is what the real server sends when an exchange is blocked.
window.fetch = async (url) => {
  const n = 120, end = 1767225600, step = 3600;
  const klines = Array.from({ length: n }, (_, i) => {
    const t = end - (n - 1 - i) * step;
    const base = 100 + Math.sin(i / 7) * 6 + i * 0.15;
    const open = Number(base.toFixed(2)), close = Number((base + Math.sin(i) * 0.8).toFixed(2));
    const high = Number((Math.max(open, close) + 0.6).toFixed(2));
    const low = Number((Math.min(open, close) - 0.6).toFixed(2));
    return [t, String(open), String(high), String(low), String(close), "10"];
  });
  return { ok: true, status: 200, json: async () => ({ synthetic: true, klines }), text: async () => "" };
};
// data.js calls the *global* fetch, which in node is undici (and it rejects a
// relative URL). Point it at the stub too.
globalThis.fetch = window.fetch;

const fails = [];
const ok = (name, cond, extra = "") => {
  if (cond) console.log(`  ok   ${name}${extra ? " — " + extra : ""}`);
  else { console.log(`  FAIL ${name} ${extra}`); fails.push(name); }
};

// --- boot the real chart module
const { loadState, saveState } = await import("../ui/src/persist.js");
// The UMD bundle defines a bare `LightweightCharts` identifier, not a global
// property, so it has to run through vm in the window's own context.
const lwcSrc = fs.readFileSync("ui/vendor/lightweight-charts.standalone.production.js", "utf8");
window.eval(lwcSrc);
if (!window.LightweightCharts) throw new Error("vendored renderer did not define LightweightCharts");
globalThis.LightweightCharts = window.LightweightCharts;

let booted = false;
try {
  await import("../ui/src/chart.js");
  booted = true;
} catch (e) {
  console.log("  FAIL boot threw:", e.message);
  fails.push("boot");
}

await new Promise((r) => setTimeout(r, 400));   // let fetch/load settle
if (window.document.getElementById("status")) {
  const st = window.document.getElementById("status").textContent;
  if (st) console.log("       status line:", st.slice(0, 120));
}

if (booted) {
  ok("page booted with the vendored renderer", true);
  const tools = [...window.document.querySelectorAll("[data-tool]")].map((b) => b.dataset.tool);
  ok("7 drawing tools in the toolbar", tools.length === 7, tools.join(","));
  const types = [...window.document.querySelectorAll("[data-chart-type]")].map((b) => b.dataset.chartType);
  ok("4 chart types in the toolbar", types.length === 4, types.join(","));

  // presets are wired to the store
  ok("preset controls render", !!window.document.getElementById("presets")
    && !!window.document.getElementById("preset-save"));

  // click each chart type: none of them may throw
  for (const t of types) {
    const btn = window.document.querySelector(`[data-chart-type="${t}"]`);
    try { btn.click(); ok(`chart type ${t} switches`, btn.classList.contains("active")); }
    catch (e) { ok(`chart type ${t} switches`, false, e.message); }
  }

  // select each drawing tool
  for (const t of tools) {
    const btn = window.document.querySelector(`[data-tool="${t}"]`);
    try { btn.click(); ok(`tool ${t} selects`, btn.classList.contains("active")); }
    catch (e) { ok(`tool ${t} selects`, false, e.message); }
  }

  // --- the real renderer cannot project without a layout, so the click→shape
  // pipeline is driven against a known projection. This tests OUR event
  // handling and geometry; the renderer's own pixel math is not under test.
  const { createDrawingLayer } = await import("../ui/src/drawings.js");
  const host = window.document.createElement("div");
  host.getBoundingClientRect = () => ({ left: 0, top: 0, width: 800, height: 400, right: 800, bottom: 400, x: 0, y: 0, toJSON() {} });
  window.document.body.appendChild(host);
  const T0 = 1767225600, SECONDS_PER_PX = 3600 / 40;   // 40px per 1h bar
  const PRICE_TOP = 600, PX_PER_UNIT = 2;   // 250 → 100 over 300px, like a real chart
  const fakeChart = {
    timeScale: () => ({
      timeToCoordinate: (t) => (t - T0) / SECONDS_PER_PX,
      coordinateToTime: (x) => T0 + x * SECONDS_PER_PX,
      getVisibleRange: () => ({ from: T0, to: T0 + 800 * SECONDS_PER_PX }),
      getVisibleLogicalRange: () => ({ from: 0, to: 800 / 40 }),
      subscribeVisibleLogicalRangeChange() {},
    }),
    subscribeCrosshairMove() {},
  };
  const fakeSeries = {
    priceToCoordinate: (p) => PRICE_TOP - p * PX_PER_UNIT,
    coordinateToPrice: (y) => (PRICE_TOP - y) / PX_PER_UNIT,
  };
  const layer = createDrawingLayer({ container: host, chart: fakeChart, series: fakeSeries });
  const svgEl = host.querySelector("svg");
  const click = (x, y) => svgEl.dispatchEvent(new window.MouseEvent("click", { clientX: x, clientY: y, bubbles: true }));

  layer.setTool("fib");
  click(120, 300); click(420, 120);
  ok("fib tool draws one line per ladder rung", svgEl.querySelectorAll("line").length >= 7,
    `${svgEl.querySelectorAll("line").length} lines`);
  ok("fib labels every rung with its price", svgEl.querySelectorAll("text").length >= 7);

  const linesAfterFib = svgEl.querySelectorAll("line").length;
  layer.setTool("ray");
  click(100, 200); click(200, 260);
  ok("ray tool extends a line", svgEl.querySelectorAll("line").length > linesAfterFib);

  layer.setTool("rect");
  click(150, 150); click(350, 260);
  ok("rect tool draws a rectangle", svgEl.querySelectorAll("rect").length >= 1);

  layer.setTool("measure");
  const linesBeforeMeasure = svgEl.querySelectorAll("line").length;
  click(200, 100); click(500, 300);
  const measureText = [...svgEl.querySelectorAll("text")].map((t) => t.textContent).find((t) => /bars/.test(t ?? ""));
  ok("measure labels Δprice, % and bars", !!measureText, measureText ?? "no label");
  ok("measure adds a line", svgEl.querySelectorAll("line").length > linesBeforeMeasure);
  ok("measure is one-shot (tool released)", layer.tool === "none");

  ok("shapes are retained across re-projections", layer.shapes.length === 4, `${layer.shapes.length} shapes`);
  layer.clear();
  ok("clear removes every shape", layer.shapes.length === 0 && svgEl.childElementCount === 0);
  layer.destroy();

  // the toolbar's clear button is wired to the live layer
  window.document.getElementById("clear-drawings").click();

  // --- presets through the real UI, not just the store
  window.prompt = () => "smoke preset";
  globalThis.prompt = window.prompt;
  window.document.getElementById("preset-save").click();
  const options = [...window.document.querySelectorAll("#presets option")].map((o) => o.textContent);
  ok("saving a preset adds it to the picker", options.includes("smoke preset"), options.join(","));
  ok("the preset is selected straight after saving",
    window.document.getElementById("presets").value === "smoke preset");

  const studiesBefore = window.document.querySelectorAll("#active .chip").length;
  window.document.getElementById("preset-delete").click();
  ok("deleting a preset empties the picker",
    [...window.document.querySelectorAll("#presets option")].every((o) => o.value === ""));
  ok("deleting a preset does not touch the chart", window.document.querySelectorAll("#active .chip").length === studiesBefore);

  // persistence: a save must produce a readable key
  saveState({ symbol: "ETHUSDT", interval: "4h", studies: [{ id: "sma", settings: { length: 50 } }] });
  const back = loadState();
  ok("state survives a reload", back.last.symbol === "ETHUSDT" && back.studies[0].id === "sma");

  const svg = window.document.querySelector(".drawing-layer");
  ok("drawing layer mounted", !!svg, svg ? `${svg.tagName}` : "no .drawing-layer");
  if (!svg) {
    const chartEl = window.document.getElementById("chart");
    console.log("       debug: #chart children =", chartEl.children.length,
      "| canvases =", chartEl.querySelectorAll("canvas").length,
      "| renderer =", typeof window.LightweightCharts?.createChart);
  }

  // Saved names and dialog labels are data, never markup. These payloads must
  // remain text even when they contain HTML/event-handler syntax.
  const hostile = `<img src=x onerror="globalThis.hostileRan=true">`;
  window.prompt = () => hostile;
  globalThis.prompt = window.prompt;
  window.document.getElementById("preset-save").click();
  const hostileOption = [...window.document.querySelectorAll("#presets option")]
    .find((option) => option.textContent === hostile);
  ok("hostile preset names stay text", !!hostileOption && !window.document.querySelector("#presets img"));

  const { openSettings, closeSettings } = await import("../ui/src/settings.js");
  openSettings({
    def: { label: "hostile", full: hostile, defaults: { note: "default" } },
    settings: { note: hostile },
    onApply: () => {}, onRemove: () => {},
  });
  ok("hostile dialog labels stay text", window.document.querySelector("#settings-modal h2")?.textContent === hostile
    && !window.document.querySelector("#settings-modal img")
    && !window.document.querySelector("#settings-modal [onerror]"));
  closeSettings();
}

console.log(fails.length ? `SMOKE FAIL (${fails.length}): ${fails.join(", ")}` : "SMOKE PASS");
process.exit(fails.length ? 1 : 0);
