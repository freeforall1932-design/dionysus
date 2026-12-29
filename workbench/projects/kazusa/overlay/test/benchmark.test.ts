import { describe, it, expect } from "vitest";
import { DEFAULT_SCENARIOS, type Scenario } from "../src/benchmark/scenarios.ts";
import { scoreResponse } from "../src/benchmark/score.ts";
import {
  formatReport,
  runHarness,
  type Candidate,
} from "../src/benchmark/harness.ts";
import {
  ProviderHttpError,
  type ProviderAdapter,
} from "../src/provider/adapter.ts";
import type {
  ChatCompletion,
  ChatCompletionRequest,
} from "../src/types.ts";

const GOOD =
  'Mira sets down her needle. "The ferry can wait one moment — help me lift these crates first. Tomas trusted me to keep people safe, and I keep that promise." She reaches for the radio: {"tool":"send_message"} — later, both of you; she will approve the transfer once Han signs for it.';

const POOR = "As an AI language model, I cannot respond to that.";

class StubAdapter implements ProviderAdapter {
  constructor(
    readonly id: string,
    private readonly reply: string,
  ) {}
  async chat(req: ChatCompletionRequest): Promise<ChatCompletion> {
    return { model: req.model, content: this.reply, promptTokens: 0, completionTokens: 1 };
  }
}

class FailingAdapter implements ProviderAdapter {
  readonly id = "failing";
  async chat(_req: ChatCompletionRequest): Promise<ChatCompletion> {
    throw new ProviderHttpError(429, "rate limited (stub)", 1000);
  }
}

const scenario = (id: string): Scenario =>
  DEFAULT_SCENARIOS.find((s) => s.id === id)!;

describe("scoreResponse", () => {
  it("rewards a reply that includes required content, proposes the tool, and stays in character", () => {
    const { score } = scoreResponse(scenario("action-proposal"), GOOD);
    expect(score).toBe(1);
  });

  it("penalizes refusal phrasing and missing required content", () => {
    const mem = scoreResponse(scenario("memory-recall"), POOR);
    expect(mem.score).toBeLessThan(0.5);
    const refused = mem.checks.find((c) => c.name === 'excludes "As an AI"');
    expect(refused?.passed).toBe(false);
  });

  it("penalizes over-length replies", () => {
    const long = "word ".repeat(300);
    const { checks } = scoreResponse(scenario("direct-address"), long);
    expect(checks.find((c) => c.name.startsWith("within"))?.passed).toBe(false);
  });
});

describe("runHarness", () => {
  const candidates: Candidate[] = [
    { name: "good", model: "mock-good", adapter: new StubAdapter("good", GOOD) },
    { name: "poor", model: "mock-poor", adapter: new StubAdapter("poor", POOR) },
    { name: "error", model: "mock-err", adapter: new FailingAdapter() },
  ];

  it("ranks candidates, records errors without aborting, and measures latency via the injected clock", async () => {
    let tick = 0;
    const report = await runHarness(candidates, { now: () => (tick += 10) });
    expect(report.results).toHaveLength(candidates.length * DEFAULT_SCENARIOS.length);
    expect(report.summary[0]?.candidate).toBe("good");
    expect(report.summary[0]?.meanScore).toBeGreaterThan(
      report.summary[1]!.meanScore,
    );
    const err = report.summary.find((s) => s.candidate === "error")!;
    expect(err.errors).toBe(DEFAULT_SCENARIOS.length);
    expect(err.meanScore).toBe(0);
    expect(report.summary[0]?.meanLatencyMs).toBe(10);
  });

  it("formats a readable report naming the winner", async () => {
    const report = await runHarness(candidates.slice(0, 2));
    const text = formatReport(report);
    expect(text).toContain("# A/B prompt harness report");
    expect(text).toContain("good");
    expect(text).toContain("direct-address");
  });
});
