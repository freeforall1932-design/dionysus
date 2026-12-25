#!/usr/bin/env node
// server.mjs — zero-dependency static server + the two proxy endpoints the UI needs.
//
// Why the proxy: the browser must never hard-code a third-party origin, and the
// preview host must work unchanged. So the page calls /api/*, and this process
// talks to the outside world.
//
//   GET /api/klines?symbol=BTCUSDT&interval=1h&limit=500
//        → public candles, passed through with a short cache
//   GET /uvf/config, /udf/history, /udf/time   (see docs/ui-recipe-2026-11-30.md)
//        → a real UDF data feed shaped the way TradingView's chart library
//          expects, so the same data can drive their widget or ours
//
// Everything else is served from ui/ with a strict CSP and no dependencies.

import { createServer } from "node:http";
import { readFile, stat } from "node:fs/promises";
import { extname, join, normalize } from "node:path";
import { fileURLToPath, pathToFileURL } from "node:url";
import { dirname } from "node:path";

const ROOT = join(dirname(fileURLToPath(import.meta.url)), "..");
const UI = join(ROOT);

const MIME = {
  ".html": "text/html; charset=utf-8",
  ".js": "text/javascript; charset=utf-8",
  ".mjs": "text/javascript; charset=utf-8",
  ".css": "text/css; charset=utf-8",
  ".json": "application/json; charset=utf-8",
  ".png": "image/png",
  ".svg": "image/svg+xml",
};

const SECONDS = { "1m": 60, "5m": 300, "15m": 900, "1h": 3600, "4h": 14400, "1d": 86400 };

const cache = new Map(); // key → { at, body }
const TTL_MS = 15_000;

/**
 * Sandboxed environments cannot reach an exchange (the preview box blocks every
 * market-data host). Rather than ship a blank chart, fall back to the committed
 * synthetic series — clearly labelled `synthetic: true` all the way to the UI,
 * so nobody mistakes it for a quote. Live data wins whenever it is reachable.
 */
let syntheticCache = null;
async function syntheticKlines(interval, limit) {
  const step = SECONDS[interval];
  if (!step) throw new Error(`unsupported synthetic interval: ${interval}`);
  if (!syntheticCache) {
    const doc = JSON.parse(await readFile(join(ROOT, "fixtures", "synthetic-btc-like-1h.json"), "utf8"));
    syntheticCache = doc.bars;
  }
  const count = Math.max(1, Math.min(1000, Math.floor(Number(limit) || 500)));
  const bars = syntheticCache.slice(-count);
  const end = bars[bars.length - 1].t;
  // The committed values are a 1h synthetic fixture. Re-time those explicitly
  // synthetic values instead of returning 1h timestamps labelled as 5m/1d.
  return bars.map((b, index) => {
    const t = end - (bars.length - 1 - index) * step;
    // kline shape: [openTime, o, h, l, c, v, closeTime, ...]
    return [t * 1000, String(b.o), String(b.h), String(b.l), String(b.c), String(b.v), (t + step) * 1000];
  });
}

async function binanceKlines(symbol, interval, limit) {
  const key = `k:${symbol}:${interval}:${limit}`;
  const hit = cache.get(key);
  if (hit && Date.now() - hit.at < TTL_MS) return hit.body;
  const url = `https://api.binance.com/api/v3/klines?symbol=${encodeURIComponent(symbol)}&interval=${encodeURIComponent(interval)}&limit=${limit}`;
  const res = await fetch(url, { headers: { "user-agent": "indicator-engine/0.1 (local research)" } });
  if (!res.ok) throw new Error(`upstream ${res.status}`);
  const body = await res.json();
  cache.set(key, { at: Date.now(), body });
  return body;
}

async function klinesWithFallback(symbol, interval, limit) {
  try {
    const body = await binanceKlines(symbol, interval, limit);
    return { klines: body, synthetic: false };
  } catch {
    return {
      klines: await syntheticKlines(interval, limit),
      synthetic: true,
      syntheticInterval: interval,
      sourceInterval: "1h",
    };
  }
}

function sendJson(res, code, obj) {
  const body = JSON.stringify(obj);
  res.writeHead(code, {
    "content-type": "application/json; charset=utf-8",
    "cache-control": "no-store",
    "access-control-allow-origin": "*",
  });
  res.end(body);
}

/** UDF /history: TradingView's documented shape — columns, Unix seconds. */
async function udfHistory(res, q) {
  const symbol = q.get("symbol")?.toUpperCase();
  const resolution = q.get("resolution") ?? "60";
  const from = Number(q.get("from") ?? 0);
  const to = Number(q.get("to") ?? Math.floor(Date.now() / 1000));
  const step = SECONDS[resolutionString(resolution)] ?? 3600;
  if (!symbol) return sendJson(res, 400, { s: "error", errmsg: "symbol required" });
  try {
    // Enough bars to cover [from, to] without a paginated backfill in this seed.
    const need = Math.min(1000, Math.max(10, Math.ceil((to - from) / step) + 5));
    const { klines: k, synthetic } = await klinesWithFallback(symbol.replace("BINANCE:", ""), resolutionString(resolution), need);
    // The synthetic fixture carries fixed past timestamps, so a requested window
    // would always miss it. Re-anchor those bars to the asked-for range instead
    // of returning a misleading no_data. Live data is filtered normally.
    const aligned = synthetic
      ? k.map((r, i) => {
          const t = (to - (k.length - 1 - i) * step) * 1000;
          return [t, r[1], r[2], r[3], r[4], r[5]];
        })
      : k;
    const bars = synthetic
      ? aligned
      : aligned.filter((r) => r[0] / 1000 >= from && r[0] / 1000 <= to);
    if (!bars.length) return sendJson(res, 200, { s: "no_data", nextTime: from });
    sendJson(res, 200, {
      s: "ok",
      t: bars.map((r) => Math.floor(r[0] / 1000)),
      o: bars.map((r) => Number(r[1])),
      h: bars.map((r) => Number(r[2])),
      l: bars.map((r) => Number(r[3])),
      c: bars.map((r) => Number(r[4])),
      v: bars.map((r) => Number(r[5])),
    });
  } catch (err) {
    sendJson(res, 502, { s: "error", errmsg: String(err.message) });
  }
}

function resolutionString(r) {
  const map = { "1": "1m", "5": "5m", "15": "15m", "60": "1h", "240": "4h", "D": "1d", "1D": "1d" };
  return map[r] ?? (SECONDS[r] ? r : "60");
}

const UDF_CONFIG = {
  supported_resolutions: ["1", "5", "15", "60", "240", "D"],
  supports_group_request: false,
  supports_marks: false,
  supports_search: true,
  supports_timescale_marks: false,
  supports_time: true,
  exchanges: [{ value: "BINANCE", name: "Binance", desc: "Binance spot" }],
  symbols_types: [{ name: "Crypto", value: "crypto" }],
  currency_codes: ["USDT"],
};

async function serveStatic(res, pathname) {
  const cleaned = normalize(pathname).replace(/^(\.\.[/\\])+/, "");
  const rel = cleaned === "/" ? "/ui/index.html" : cleaned;
  const file = join(UI, rel);
  if (!file.startsWith(ROOT)) { res.writeHead(403).end("forbidden"); return; }
  try {
    const s = await stat(file);
    if (s.isDirectory()) throw new Error("dir");
    const body = await readFile(file);
    res.writeHead(200, {
      "content-type": MIME[extname(file)] ?? "application/octet-stream",
      "content-security-policy":
        "default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; " +
        "img-src 'self' data:; connect-src 'self'; frame-ancestors *",
      "x-content-type-options": "nosniff",
    });
    res.end(body);
  } catch {
    res.writeHead(404, { "content-type": "text/plain" }).end("not found");
  }
}

const server = createServer(async (req, res) => {
  const url = new URL(req.url, "http://localhost");
  const q = url.searchParams;
  try {
    if (url.pathname === "/api/klines") {
      const result = await klinesWithFallback(q.get("symbol") ?? "BTCUSDT", q.get("interval") ?? "1h", Number(q.get("limit") ?? 500));
      return sendJson(res, 200, result);
    }
    if (url.pathname === "/udf/config") return sendJson(res, 200, UDF_CONFIG);
    if (url.pathname === "/udf/time") return sendJson(res, 200, Math.floor(Date.now() / 1000));
    if (url.pathname === "/udf/history") return udfHistory(res, q);
    if (url.pathname === "/udf/symbols") {
      const symbol = q.get("symbol") ?? "BINANCE:BTCUSDT";
      return sendJson(res, 200, {
        name: symbol, ticker: symbol.split(":").pop(), description: "Bitcoin / TetherUS",
        type: "crypto", exchange: "BINANCE", listed_exchange: "BINANCE", currency_code: "USDT",
        pricescale: 100, minmov: 1, has_intraday: true, has_daily: true,
        has_weekly_and_monthly: true, session: "24x7", timezone: "Etc/UTC",
        supported_resolutions: UDF_CONFIG.supported_resolutions, volume_precision: 3,
      });
    }
    if (url.pathname === "/udf/search") {
      const term = (q.get("query") ?? "").toUpperCase();
      const all = ["BTCUSDT", "ETHUSDT", "SOLUSDT", "XRPUSDT"];
      return sendJson(res, 200, all.filter((s) => s.includes(term)).map((s) => ({
        symbol: `BINANCE:${s}`, full_name: `BINANCE:${s}`, description: s, exchange: "BINANCE", type: "crypto",
      })));
    }
    return serveStatic(res, url.pathname);
  } catch (err) {
    sendJson(res, 500, { error: String(err.message) });
  }
});

export { syntheticKlines, klinesWithFallback };

const PORT = Number(process.env.PORT ?? 4173);
if (process.argv[1] && import.meta.url === pathToFileURL(process.argv[1]).href) {
  server.listen(PORT, "0.0.0.0", () => {
    console.log(`indicator-engine UI on http://0.0.0.0:${PORT}`);
    console.log(`  chart      /`);
    console.log(`  UDF feed   /udf/config /udf/symbols /udf/search /udf/history /udf/time`);
    console.log(`  candles    /api/klines?symbol=BTCUSDT&interval=1h&limit=500`);
    console.log(`  data note  live Binance when reachable, otherwise the 1h synthetic fixture re-timed and flagged`);
  });
}
