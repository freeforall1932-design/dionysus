// contract.test.js — CP-0 contract tests.
// They check the *shape of the evidence*, not indicator math (that is CP-5/CP-6).
// Run: node --test tests/

import test from "node:test";
import assert from "node:assert/strict";
import { readdirSync, readFileSync } from "node:fs";
import { fileURLToPath } from "node:url";
import { dirname, join } from "node:path";

const here = dirname(fileURLToPath(import.meta.url));
const root = dirname(here);
const fixturesDir = join(root, "fixtures");

const fixtures = readdirSync(fixturesDir)
  .filter((f) => f.endsWith(".json"))
  .map((f) => ({ file: f, doc: JSON.parse(readFileSync(join(fixturesDir, f), "utf8")) }));

test("at least one fixture is committed", () => {
  assert.ok(fixtures.length > 0, "fixtures/ has no probes yet");
});

for (const { file, doc } of fixtures) {
  test(`${file}: bars are ordered, OHLC is coherent, timestamps are unique`, () => {
    assert.ok(Array.isArray(doc.bars) && doc.bars.length > 0, "bars must be non-empty");
    let lastT = -Infinity;
    const seen = new Set();
    for (const b of doc.bars) {
      assert.ok(b.t > lastT, `${file}: bar timestamps must strictly increase`);
      lastT = b.t;
      assert.ok(!seen.has(b.t), `${file}: duplicate bar timestamp ${b.t}`);
      seen.add(b.t);
      assert.ok(b.h >= b.l, `${file}: high < low at t=${b.t}`);
      assert.ok(b.h >= Math.max(b.o, b.c) && b.l <= Math.min(b.o, b.c),
        `${file}: OHLC out of range at t=${b.t}`);
    }
  });

  test(`${file}: every expected point lands on a real bar`, () => {
    const ts = new Set(doc.bars.map((b) => b.t));
    for (const e of doc.expected) {
      assert.ok(ts.has(e.t), `${file}: expected value at t=${e.t} has no bar`);
    }
  });

  test(`${file}: expectations respect the declared tolerance and per-output warm-up`, () => {
    assert.ok(doc.tolerance && typeof doc.tolerance.absolute === "number",
      `${file}: tolerance.absolute is required`);
    // The warm-up rule is per *series*, not across the flat list: a multi-output
    // study (macd/signal/hist, k/d) legitimately has nulls for one output while
    // another already has values, so group by output and check the prefix there.
    const byOutput = new Map();
    for (const e of doc.expected) {
      if (!byOutput.has(e.output)) byOutput.set(e.output, []);
      byOutput.get(e.output).push(e);
    }
    for (const [output, points] of byOutput) {
      points.sort((a, b) => a.t - b.t);
      let seenValue = false;
      for (const e of points) {
        if (e.value !== null) seenValue = true;
        else if (seenValue) assert.fail(`${file}: ${output} has a null after a value at t=${e.t}`);
      }
    }
  });

  test(`${file}: a session reading carries owner consent`, () => {
    if (doc.source?.kind !== "own-session-reading") return;
    assert.equal(doc.source.consented_by_owner, true, "own-session-reading without consent is not committable");
    assert.ok(doc.source.plan_tier, "own-session-reading needs a plan tier");
  });
}

// The one arithmetic claim in the example fixture, recomputed from the public
// definition of a simple moving average, so the committed numbers cannot rot.
test("sma-synthetic-example expectations match the SMA definition", () => {
  const f = fixtures.find((x) => x.doc.id === "sma-synthetic-example");
  assert.ok(f, "example fixture is missing");
  const { bars, settings, expected, tolerance } = f.doc;
  const len = settings.length;
  const closes = bars.map((b) => b.c);
  for (const e of expected) {
    const i = bars.findIndex((b) => b.t === e.t);
    if (i + 1 < len) {
      assert.equal(e.value, null, `bar ${i} is inside warm-up and must be null`);
      continue;
    }
    const window = closes.slice(i + 1 - len, i + 1);
    const mean = window.reduce((a, b) => a + b, 0) / len;
    assert.ok(Math.abs(mean - e.value) <= tolerance.absolute,
      `bar ${i}: expected ${e.value}, definition gives ${mean}`);
  }
});
