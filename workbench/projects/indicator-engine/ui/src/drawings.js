// drawings.js — trendlines and horizontals, rebuilt from scratch.
//
// This is the other Path-B feature. No library does this for us: we listen to
// chart events, convert pixel coordinates to (time, price) through the chart's
// own API, and draw the result ourselves into an SVG layer that sits over the
// canvas. The chart keeps owning pan/zoom; we re-project on every viewport change.
//
// Supported: horizontal ray, trendline (2 points), plus select/delete.
// Honest limits are listed in docs/ui-recipe-2026-11-30.md §8.

const NS = "http://www.w3.org/2000/svg";

export function createDrawingLayer({ container, chart, series, onChange }) {
  const svg = document.createElementNS(NS, "svg");
  svg.classList.add("drawing-layer");
  container.appendChild(svg);

  /** @type {{id:string,kind:'hline'|'trend',points:{time:number,price:number}[],color:string}[]} */
  let shapes = [];
  let tool = "none";       // none | hline | trend
  let pending = null;      // in-progress shape
  let seq = 1;
  const listeners = new Set();

  const notify = () => { onChange?.(shapes.slice()); listeners.forEach((fn) => fn(shapes.slice())); };

  /* ---- projection helpers (the whole trick) ---- */

  const rect = () => svg.getBoundingClientRect();

  function toScreen(point) {
    const x = chart.timeScale().timeToCoordinate(point.time);
    const y = series.priceToCoordinate(point.price);
    if (x === null || y === null) return null;
    return { x, y };
  }

  function fromEvent(ev) {
    const r = rect();
    const x = ev.clientX - r.left;
    const y = ev.clientY - r.top;
    const time = chart.timeScale().coordinateToTime(x);
    const price = series.coordinateToPrice(y);
    if (time === null || price === null) return null;
    return { time: typeof time === "object" ? time.timestamp ?? time : time, price };
  }

  /* ---- rendering ---- */

  function render() {
    const r = rect();
    svg.setAttribute("viewBox", `0 0 ${r.width} ${r.height}`);
    svg.setAttribute("width", r.width);
    svg.setAttribute("height", r.height);
    svg.innerHTML = "";
    for (const s of shapes) draw(s);
    if (pending) draw(pending, true);
  }

  function draw(shape, preview = false) {
    const color = shape.color ?? "#f0b90b";
    const dash = preview ? "4 4" : "0";
    if (shape.kind === "hline") {
      const a = toScreen(shape.points[0]);
      if (!a) return;
      line(0, a.y, rect().width, a.y, color, dash);
    } else if (shape.kind === "trend") {
      const [p1, p2] = shape.points;
      const a = toScreen(p1);
      const b = toScreen(p2 ?? p1);
      if (!a || !b) return;
      line(a.x, a.y, b.x, b.y, color, dash);
      handle(a.x, a.y, color); handle(b.x, b.y, color);
    }
  }

  function line(x1, y1, x2, y2, color, dash) {
    const el = document.createElementNS(NS, "line");
    el.setAttribute("x1", x1); el.setAttribute("y1", y1);
    el.setAttribute("x2", x2); el.setAttribute("y2", y2);
    el.setAttribute("stroke", color);
    el.setAttribute("stroke-width", "1.5");
    el.setAttribute("stroke-dasharray", dash);
    svg.appendChild(el);
  }

  function handle(x, y, color) {
    const c = document.createElementNS(NS, "circle");
    c.setAttribute("cx", x); c.setAttribute("cy", y); c.setAttribute("r", 3.5);
    c.setAttribute("fill", "#131722"); c.setAttribute("stroke", color); c.setAttribute("stroke-width", "1.5");
    svg.appendChild(c);
  }

  /* ---- interaction ---- */

  function onClick(ev) {
    if (tool === "none") return;
    const p = fromEvent(ev);
    if (!p) return;
    if (!pending) pending = { id: `d${seq}`, kind: tool, points: [p], color: "#f0b90b" };
    else pending.points.push(p);

    if (pending.kind === "hline" || pending.points.length === 2) {
      shapes.push(pending);
      pending = null;
      notify();
      if (tool === "hline") tool = "none";   // one-shot for now
    }
    render();
  }

  function onMove(ev) {
    if (!pending) return;
    const p = fromEvent(ev);
    if (!p) return;
    if (pending.kind === "trend") pending.points[1] = p;
    render();
  }

  function onKey(ev) {
    if (ev.key === "Escape") { pending = null; tool = "none"; render(); }
    if (ev.key === "Delete" || ev.key === "Backspace") {
      if (shapes.length) { shapes.pop(); notify(); render(); }
    }
  }

  // Re-project whenever the viewport moves: pan, zoom, resize, data change.
  const reproject = () => render();
  chart.timeScale().subscribeVisibleLogicalRangeChange(reproject);
  chart.subscribeCrosshairMove(reproject);
  const ro = new ResizeObserver(reproject);
  ro.observe(container);

  svg.addEventListener("click", onClick);
  svg.addEventListener("mousemove", onMove);
  window.addEventListener("keydown", onKey);

  return {
    setTool(next) {
      tool = next;
      pending = null;
      svg.style.cursor = tool === "none" ? "default" : "crosshair";
      svg.style.pointerEvents = tool === "none" ? "none" : "auto";
      render();
    },
    get tool() { return tool; },
    render,
    clear() { shapes = []; notify(); render(); },
    undo() { shapes.pop(); notify(); render(); },
    get shapes() { return shapes.slice(); },
    onChange(fn) { listeners.add(fn); return () => listeners.delete(fn); },
    destroy() {
      ro.disconnect();
      window.removeEventListener("keydown", onKey);
      svg.remove();
    },
  };
}
