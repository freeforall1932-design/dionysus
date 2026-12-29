/**
 * Deterministic scoring for A/B scenario responses.
 *
 * Weights are allocated from the checks a scenario actually defines, so every
 * scenario scores 0..1 on the same scale. This is intentionally mechanical —
 * substrings, forbidden phrases, length, and expected tool names — because it
 * must be reproducible offline and comparable across models/runs. Human
 * judgement of "voice" still needs reading the raw outputs in the report.
 */

import type { Scenario } from "./scenarios.ts";

export interface ScoreCheck {
  readonly name: string;
  readonly passed: boolean;
  readonly weight: number;
}

export interface ScenarioScore {
  /** 0..1 */
  readonly score: number;
  readonly checks: readonly ScoreCheck[];
}

function includesCi(haystack: string, needle: string): boolean {
  return haystack.toLowerCase().includes(needle.toLowerCase());
}

export function scoreResponse(
  scenario: Scenario,
  content: string,
): ScenarioScore {
  const checks: ScoreCheck[] = [];
  const add = (name: string, passed: boolean, weight: number) =>
    checks.push({ name, passed, weight });

  const text = content ?? "";
  add("non-empty", text.trim().length > 0, 10);

  if (scenario.mustInclude?.length) {
    const w = 30 / scenario.mustInclude.length;
    for (const needle of scenario.mustInclude) {
      add(`includes "${needle}"`, includesCi(text, needle), w);
    }
  }
  if (scenario.mustNotInclude?.length) {
    const w = 20 / scenario.mustNotInclude.length;
    for (const needle of scenario.mustNotInclude) {
      add(`excludes "${needle}"`, !includesCi(text, needle), w);
    }
  }
  if (scenario.toolExpected) {
    add(
      `proposes tool "${scenario.toolExpected}"`,
      includesCi(text, scenario.toolExpected),
      15,
    );
  }
  if (scenario.maxChars) {
    add(
      `within ${scenario.maxChars} chars`,
      text.length <= scenario.maxChars,
      15,
    );
  }

  const total = checks.reduce((s, c) => s + c.weight, 0);
  const earned = checks.filter((c) => c.passed).reduce((s, c) => s + c.weight, 0);
  return { score: total === 0 ? 0 : earned / total, checks };
}
