#!/usr/bin/env node
// run.mjs — the parity harness.
//
// Loads every fixture, recomputes the indicator with the engine, compares against
// the fixture's `expected` points within its declared tolerance, and writes a
// report that validates against schemas/parity-report.schema.json.
//
// Rules it refuses to break (see parity/README.md):
//   * `source.kind: "engine-self"` fixtures are excluded from the verdict — a value
//     the engine produced cannot prove the engine.
//   * An unimplemented indicator is reported as `blocked`, never skipped silently.
//   * Tolerance comes from the fixture, never from this file.
//   * Exit code is 0 only when every checked value matched and no unaccepted
//     difference remains.
//
// Usage:
//   node parity/run.mjs [--fixtures fixtures] [--out parity/parity-report.json]
//   node parity/run.mjs --allow-accepted     # green if every residue is accepted

import { readdirSync, readFileSync, writeFileSync, mkdirSync } from "node:fs";
import { dirname, join, resolve } from "node:path";
import { fileURLToPath } from "node:url";
import { computeIndicator, INDICATOR_IDS } from "../ui/src/indicators.js";

const HERE = dirname(fileURLToPath(import.meta.url));
const PROJECT = resolve(HERE, "..");
const ENGINE_VERSION = JSON.parse(readFileSync(join(PROJECT, "package.json"), "utf8")).version;

function arg(name, fallback) {
  const i = process.argv.indexOf(name);
  return i >= 0 && process.argv[i + 1] ? process.argv[i + 1] : fallback;
}
const allowAccepted = process.argv.includes("--allow-accepted");
const fixturesDir = resolve(PROJECT, arg("--fixtures", "fixtures"));
const outPath = resolve(PROJECT, arg("--out", "parity/parity-report.json"));

const klinesToBars = (bars) =>
  bars.map((b) => ({ time: Math.floor(b.t / 1000), open: b.o, high: b.h, low: b.l, close: b.c, volume: b.v ?? 0 }));

const report = {
  schema_version: 1,
  generated_at: new Date().toISOString(),
  engine_version: ENGINE_VERSION,
  suite: [],
  indicators: [],
  summary: { indicators_total: 0, indicators_pass: 0, values_checked: 0, values_matched: 0, unaccepted_differences: 0, external_probes: 0, scope: "self-consistency", verdict: "fail" },
};

const files = readdirSync(fixturesDir).filter((f) => f.endsWith(".json")).sort();
if (!files.length) {
  console.error(`no fixtures in ${fixturesDir}`);
  process.exit(2);
}

const byIndicator = new Map();
const EXTERNAL = new Set(["binance-public", "own-session-reading"]);

for (const file of files) {
  const fixture = JSON.parse(readFileSync(join(fixturesDir, file), "utf8"));
  // Everything in fixtures/ should be a fixture, but a report written into the
  // same directory must not be mistaken for one (it has no bars and would take
  // the whole run down).
  if (typeof fixture.indicator !== "string" || !Array.isArray(fixture.bars)) {
    console.error(`  skip ${file}: not a probe fixture (no indicator/bars)`);
    report.skipped_files = [...(report.skipped_files ?? []), join("fixtures", file)];
    continue;
  }
  report.suite.push(join("fixtures", file));

  const id = fixture.indicator;
  if (!byIndicator.has(id)) {
    byIndicator.set(id, { indicator: id, status: "no-probes", checked: 0, matched: 0, max_abs_error: 0, differences: [] });
  }
  const entry = byIndicator.get(id);

  // Only count a probe as external once it has actually been compared. A
  // fixture whose indicator is unimplemented, or one that is skipped, must not
  // be able to promote the run from self-consistency to parity.
  const isExternal = EXTERNAL.has(fixture.source?.kind);

  if (fixture.source?.kind === "engine-self") {
    entry.note = "engine-self fixture excluded from the verdict";
    continue;
  }
  if (!INDICATOR_IDS.includes(id)) {
    entry.status = "blocked";
    entry.note = `no implementation for ${id}`;
    continue;
  }

  const bars = klinesToBars(fixture.bars);
  const tolerance = Math.max(fixture.tolerance?.absolute ?? 0, 0);
  let out;
  try {
    out = computeIndicator(id, bars, fixture.settings ?? {});
  } catch (err) {
    entry.status = "blocked";
    entry.note = `compute failed: ${err.message}`;
    continue;
  }

  let compared = 0;
  const indexByTime = new Map(fixture.bars.map((b, i) => [b.t, i]));
  for (const exp of fixture.expected) {
    const i = indexByTime.get(exp.t);
    if (i === undefined) {
      entry.differences.push({ probe: fixture.id, output: exp.output, t: exp.t, expected: exp.value, actual: null, delta: null, accepted: false, reason: "expectation has no bar" });
      entry.checked += 1;
      continue;
    }
    const actual = out[exp.output]?.[i] ?? null;
    entry.checked += 1;
    compared += 1;
    const bothNull = exp.value === null && actual === null;
    const close = exp.value !== null && actual !== null && Math.abs(exp.value - actual) <= tolerance;
    if (bothNull || close) {
      entry.matched += 1;
      if (close) entry.max_abs_error = Math.max(entry.max_abs_error, Math.abs(exp.value - actual));
    } else {
      const delta = exp.value !== null && actual !== null ? actual - exp.value : null;
      entry.differences.push({
        probe: fixture.id, output: exp.output, t: exp.t,
        expected: exp.value, actual, delta, accepted: false,
        reason: exp.value === null || actual === null ? "null/non-null mismatch" : `|delta| ${Math.abs(delta)} > tolerance ${tolerance}`,
      });
    }
  }
  if (isExternal && compared > 0) report.summary.external_probes += 1;
}

report.indicators = [...byIndicator.values()].sort((a, b) => String(a.indicator).localeCompare(String(b.indicator)));
for (const ind of report.indicators) {
  ind.max_abs_error = Number((ind.max_abs_error ?? 0).toFixed(12));
  if (ind.status !== "blocked") {
    ind.status = ind.checked === 0 ? "no-probes" : ind.differences.every((d) => d.accepted) ? "pass" : "fail";
  }
  report.summary.indicators_total += 1;
  report.summary.values_checked += ind.checked;
  report.summary.values_matched += ind.matched;
  report.summary.unaccepted_differences += ind.differences.filter((d) => !d.accepted).length;
  if (ind.status === "pass") report.summary.indicators_pass += 1;
}

// The verdict must not overclaim. With no external probes this run proves only
// that two independent implementations agree — useful, but not parity.
const allGreen =
  report.summary.unaccepted_differences === 0 &&
  report.summary.indicators_pass === report.summary.indicators_total;
report.summary.scope = report.summary.external_probes > 0 ? "parity" : "self-consistency";
report.summary.verdict = !allGreen ? "fail" : report.summary.scope === "parity" ? "pass" : "self-consistent";

mkdirSync(dirname(outPath), { recursive: true });
writeFileSync(outPath, `${JSON.stringify(report, null, 2)}\n`);

const s = report.summary;
console.log(`parity: ${s.verdict.toUpperCase()}  (scope: ${s.scope}, external probes: ${s.external_probes})`);
for (const ind of report.indicators) {
  const flag = ind.status === "pass" ? "ok  " : ind.status === "fail" ? "FAIL" : ind.status.padEnd(4);
  console.log(`  ${flag} ${ind.indicator.padEnd(10)} ${ind.matched}/${ind.checked} matched  max|err| ${ind.max_abs_error}`);
}
console.log(`  ${s.indicators_pass}/${s.indicators_total} indicators, ${s.values_matched}/${s.values_checked} values, ${s.unaccepted_differences} unaccepted differences`);
console.log(`  report: ${outPath}`);
if (s.scope === "self-consistency") {
  console.log("  NOTE: no fixture carries external values. This run proves the JS engine and the");
  console.log("        independent Python implementation agree — it does NOT prove parity with");
  console.log("        anything. Add a binance-public or consented own-session probe (E-3) to");
  console.log("        move the scope to `parity`.");
}

const failed = s.verdict === "fail" && !(allowAccepted && s.unaccepted_differences === 0);
process.exit(failed ? 1 : 0);
