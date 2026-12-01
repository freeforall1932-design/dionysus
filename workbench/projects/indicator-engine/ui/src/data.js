// data.js — candles in, TV-shaped bars out.
//
// Source: Binance public REST (`/api/v3/klines`), no key, no account. We fetch it
// through our own `/api/klines` proxy (server.mjs) so the browser never talks to
// a third-party origin directly and the preview host works unchanged.
//
// Mapping is the same one a UDF data feed does: klines are
// [openTime, open, high, low, close, volume, closeTime, ...] with numbers as
// strings; lightweight-charts wants { time (seconds), open, high, low, close,
// volume } with numbers.

const INTERVAL_MINUTES = { "1m": 1, "5m": 5, "15m": 15, "1h": 60, "4h": 240, "1d": 1440 };

/** @returns {Promise<{klines:any[], synthetic?:boolean}>} */
export async function fetchKlines(symbol, interval, limit = 500) {
  const url = `/api/klines?symbol=${encodeURIComponent(symbol)}&interval=${encodeURIComponent(interval)}&limit=${limit}`;
  const res = await fetch(url);
  if (!res.ok) throw new Error(`HTTP ${res.status}`);
  const doc = await res.json();
  if (!Array.isArray(doc.klines)) throw new Error("unexpected payload");
  return doc;   // { klines, synthetic }
}

/** @returns {{time:number,open:number,high:number,low:number,close:number,volume:number}[]} */
export function barsFromKlines(klines) {
  return klines.map((k) => ({
    time: Math.floor(Number(k[0]) / 1000),
    open: Number(k[1]),
    high: Number(k[2]),
    low: Number(k[3]),
    close: Number(k[4]),
    volume: Number(k[5]),
  }));
}

/** Bar duration in seconds, for the UDF `resolution` mapping shown in the docs. */
export function barSeconds(interval) {
  return (INTERVAL_MINUTES[interval] ?? 60) * 60;
}
