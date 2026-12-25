import test from "node:test";
import assert from "node:assert/strict";

import { klinesWithFallback, syntheticKlines } from "../ui/server.mjs";


test("synthetic fallback re-times every supported interval", async () => {
  for (const [interval, seconds] of Object.entries({ "1m": 60, "5m": 300, "15m": 900, "1h": 3600, "4h": 14400, "1d": 86400 })) {
    const bars = await syntheticKlines(interval, 12);
    assert.equal(bars.length, 12, interval);
    for (let i = 0; i < bars.length; i++) {
      assert.equal(bars[i][6] - bars[i][0], seconds * 1000, `${interval} close time`);
      if (i) assert.equal(bars[i][0] - bars[i - 1][0], seconds * 1000, `${interval} spacing`);
    }
  }
  await assert.rejects(() => syntheticKlines("not-an-interval", 10), /unsupported/);
});


test("fallback response identifies the source and requested synthetic interval", async () => {
  const originalFetch = globalThis.fetch;
  globalThis.fetch = async () => { throw new Error("offline test"); };
  try {
    const result = await klinesWithFallback("BTCUSDT", "15m", 8);
    assert.equal(result.synthetic, true);
    assert.equal(result.syntheticInterval, "15m");
    assert.equal(result.sourceInterval, "1h");
    assert.equal(result.klines.length, 8);
    assert.equal(result.klines[0][6] - result.klines[0][0], 900_000);
  } finally {
    globalThis.fetch = originalFetch;
  }
});
