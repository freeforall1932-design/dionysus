/**
 * A/B harness runner: executes every scenario against every candidate
 * sequentially (one request at a time — friendly to provider RPM limits),
 * scores responses deterministically, and aggregates a ranking.
 *
 * Candidates are ordinary ProviderAdapters, so the same harness runs against
 * MockProvider (offline tests/demo), KoboldCpp/Ollama locally, or hosted
 * Google models (Helium / Flash-Lite / Gemma) with a real key. Per-run errors
 * (e.g. 429s) are recorded instead of aborting the whole comparison.
 */

import type { ProviderAdapter } from "../provider/adapter.ts";
import { DEFAULT_SCENARIOS, type Scenario } from "./scenarios.ts";
import { scoreResponse, type ScoreCheck } from "./score.ts";

export interface Candidate {
  readonly name: string;
  readonly model: string;
  readonly adapter: ProviderAdapter;
  readonly reasoningEffort?: string;
  readonly temperature?: number;
}

export interface RunResult {
  readonly candidate: string;
  readonly model: string;
  readonly scenarioId: string;
  readonly content: string;
  readonly latencyMs: number;
  /** 0..1 deterministic score; 0 on error. */
  readonly score: number;
  readonly checks: readonly ScoreCheck[];
  readonly error?: string;
}

export interface CandidateSummary {
  readonly candidate: string;
  readonly model: string;
  readonly meanScore: number;
  readonly meanLatencyMs: number;
  readonly errors: number;
  readonly runs: number;
  /** Scenarios where this candidate scored strictly best (or tied-best first). */
  readonly wins: number;
}

export interface HarnessReport {
  readonly results: readonly RunResult[];
  /** Sorted by mean score desc, then mean latency asc. */
  readonly summary: readonly CandidateSummary[];
}

export interface HarnessOptions {
  readonly scenarios?: readonly Scenario[];
  /** Monotonic clock in ms; injected in tests for deterministic latencies. */
  readonly now?: () => number;
  readonly maxTokens?: number;
  readonly temperature?: number;
}

export async function runHarness(
  candidates: readonly Candidate[],
  opts: HarnessOptions = {},
): Promise<HarnessReport> {
  const scenarios = opts.scenarios ?? DEFAULT_SCENARIOS;
  const now = opts.now ?? (() => performance.now());
  const results: RunResult[] = [];

  for (const candidate of candidates) {
    for (const scenario of scenarios) {
      const started = now();
      try {
        const completion = await candidate.adapter.chat({
          model: candidate.model,
          messages: scenario.messages,
          maxTokens: scenario.maxTokens ?? opts.maxTokens ?? 300,
          temperature: candidate.temperature ?? opts.temperature ?? 0.7,
          reasoningEffort: candidate.reasoningEffort,
        });
        const latencyMs = now() - started;
        const { score, checks } = scoreResponse(scenario, completion.content);
        results.push({
          candidate: candidate.name,
          model: candidate.model,
          scenarioId: scenario.id,
          content: completion.content,
          latencyMs,
          score,
          checks,
        });
      } catch (err) {
        results.push({
          candidate: candidate.name,
          model: candidate.model,
          scenarioId: scenario.id,
          content: "",
          latencyMs: now() - started,
          score: 0,
          checks: [],
          error: err instanceof Error ? err.message : String(err),
        });
      }
    }
  }

  const wins = new Map<string, number>();
  for (const scenario of scenarios) {
    let bestScore = -1;
    let bestCandidate = "";
    for (const r of results.filter((x) => x.scenarioId === scenario.id)) {
      if (r.score > bestScore) {
        bestScore = r.score;
        bestCandidate = r.candidate;
      }
    }
    if (bestCandidate) wins.set(bestCandidate, (wins.get(bestCandidate) ?? 0) + 1);
  }

  const summary: CandidateSummary[] = candidates.map((c) => {
    const runs = results.filter((r) => r.candidate === c.name);
    const mean = (xs: readonly number[]) =>
      xs.length === 0 ? 0 : xs.reduce((a, b) => a + b, 0) / xs.length;
    return {
      candidate: c.name,
      model: c.model,
      meanScore: mean(runs.map((r) => r.score)),
      meanLatencyMs: mean(runs.map((r) => r.latencyMs)),
      errors: runs.filter((r) => r.error).length,
      runs: runs.length,
      wins: wins.get(c.name) ?? 0,
    };
  });
  summary.sort(
    (a, b) => b.meanScore - a.meanScore || a.meanLatencyMs - b.meanLatencyMs,
  );

  return { results, summary };
}

/** Human-readable Markdown report (also the CLI's default output format). */
export function formatReport(report: HarnessReport): string {
  const lines: string[] = [
    "# A/B prompt harness report",
    "",
    "| Candidate | Model | Mean score | Mean latency (ms) | Scenario wins | Errors |",
    "|---|---|---:|---:|---:|---:|",
  ];
  for (const s of report.summary) {
    lines.push(
      `| ${s.candidate} | ${s.model} | ${s.meanScore.toFixed(2)} | ${Math.round(s.meanLatencyMs)} | ${s.wins} | ${s.errors}/${s.runs} |`,
    );
  }
  lines.push("", "## Per-scenario best", "");
  const scenarioIds = [...new Set(report.results.map((r) => r.scenarioId))];
  for (const id of scenarioIds) {
    const runs = report.results.filter((r) => r.scenarioId === id);
    const best = runs.reduce((a, b) => (b.score > a.score ? b : a), runs[0]!);
    lines.push(
      `- ${id}: **${best.candidate}** (${best.score.toFixed(2)}) — "${best.content.slice(0, 120).replace(/\s+/g, " ")}"`,
    );
  }
  return lines.join("\n");
}
