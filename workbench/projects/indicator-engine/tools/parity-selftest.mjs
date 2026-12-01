// parity-selftest.mjs — proves the honesty gate both ways.
//
// The harness is only trustworthy if it can be made to say both "pass" and
// "fail", and if its scope can actually change. These cases build throwaway
// fixtures in a temp directory (never in fixtures/) from an existing synthetic
// one, so they need no network and commit nothing.
//
//  1. external probe, matching values  → scope parity, verdict pass
//  2. external probe, values off by 5  → verdict fail, exit 1
//  3. synthetic values only            → scope self-consistency, verdict self-consistent
//  4. external fixture for an unknown study → scope stays self-consistency (nothing compared)

import { execFileSync } from "node:child_process";
import { mkdtempSync, readFileSync, writeFileSync, mkdirSync, rmSync } from "node:fs";
import { tmpdir } from "node:os";
import { join, dirname } from "node:path";
import { fileURLToPath } from "node:url";

const here = dirname(fileURLToPath(import.meta.url));
const root = join(here, "..");
const base = JSON.parse(readFileSync(join(root, "fixtures/sma-20-synthetic.json"), "utf8"));

const fails = [];
const ok = (name, cond, extra = "") => {
  if (cond) console.log(`  ok   ${name}${extra ? " — " + extra : ""}`);
  else { console.log(`  FAIL ${name} ${extra}`); fails.push(name); }
};

function run(fixtures, label) {
  const out = join(fixtures, "report.json");
  let status = 0, stdout = "";
  try {
    stdout = execFileSync(process.execPath, [join(root, "parity/run.mjs"), "--fixtures", fixtures, "--out", out],
      { encoding: "utf8", cwd: root });
  } catch (e) {
    status = e.status ?? 1;
    stdout = String(e.stdout ?? "");
  }
  const report = JSON.parse(readFileSync(out, "utf8"));
  return { status, stdout, summary: report.summary, label };
}

const external = (extra = {}) => ({
  ...base,
  source: { kind: "own-session-reading", consented_by_owner: true, plan_tier: "free", note: "self-test" },
  ...extra,
});

// 1 — external, matching
{
  const d = mkdtempSync(join(tmpdir(), "parity-ok-"));
  writeFileSync(join(d, "p.json"), JSON.stringify(external({ id: "selftest-external-ok" })));
  const r = run(d, "external ok");
  ok("matching external probe passes", r.summary.verdict === "pass" && r.status === 0, r.summary.verdict);
  ok("matching external probe is scoped parity", r.summary.scope === "parity", r.summary.scope);
  ok("external probe is counted", r.summary.external_probes === 1, String(r.summary.external_probes));
  rmSync(d, { recursive: true, force: true });
}

// 2 — external, wrong values
{
  const d = mkdtempSync(join(tmpdir(), "parity-bad-"));
  const bad = external({ id: "selftest-external-bad" });
  bad.expected = bad.expected.map((e) => (e.value === null ? e : { ...e, value: e.value + 5 }));
  writeFileSync(join(d, "p.json"), JSON.stringify(bad));
  const r = run(d, "external bad");
  ok("a wrong external probe fails the run", r.summary.verdict === "fail" && r.status === 1, r.summary.verdict);
  ok("its differences are counted", r.summary.unaccepted_differences === 5, String(r.summary.unaccepted_differences));
  rmSync(d, { recursive: true, force: true });
}

// 3 — synthetic only
{
  const d = mkdtempSync(join(tmpdir(), "parity-self-"));
  const self = { ...base, id: "selftest-synthetic", source: { kind: "synthetic" } };
  writeFileSync(join(d, "p.json"), JSON.stringify(self));
  const r = run(d, "synthetic");
  ok("synthetic-only run is scoped self-consistency", r.summary.scope === "self-consistency", r.summary.scope);
  ok("synthetic-only run never says pass", r.summary.verdict === "self-consistent", r.summary.verdict);
  ok("the console says so out loud", /does NOT prove parity/.test(r.stdout));
  rmSync(d, { recursive: true, force: true });
}

// 4 — external, but for a study we do not implement
{
  const d = mkdtempSync(join(tmpdir(), "parity-unknown-"));
  const unknown = external({ id: "selftest-external-unknown", indicator: "notaStudy" });
  writeFileSync(join(d, "p.json"), JSON.stringify(unknown));
  const r = run(d, "external unknown");
  ok("an uncompared external fixture cannot promote the scope",
    r.summary.scope === "self-consistency" && r.summary.external_probes === 0,
    `${r.summary.scope}/${r.summary.external_probes}`);
  rmSync(d, { recursive: true, force: true });
}

console.log(fails.length ? `PARITY SELFTEST FAIL (${fails.length}): ${fails.join(", ")}` : "PARITY SELFTEST PASS");
process.exit(fails.length ? 1 : 0);
