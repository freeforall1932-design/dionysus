import { describe, it, expect, vi } from "vitest";
import {
  MockProvider,
  OpenAICompatibleAdapter,
  ProviderHttpError,
  NonReplayableCompletionError,
  withRetryAfter,
  type FetchImpl,
} from "../src/provider/adapter.ts";
import { StickyRouter } from "../src/provider/router.ts";
import type { ChatCompletionRequest, ProviderConfig } from "../src/types.ts";

const req: ChatCompletionRequest = {
  model: "local-model",
  messages: [{ role: "user", content: "hello" }],
};

describe("MockProvider", () => {
  it("returns a completion and records the request", async () => {
    const p = new MockProvider("mock", { content: "hi there" });
    const c = await p.chat(req);
    expect(c.content).toBe("hi there");
    expect(p.recordedRequests()).toHaveLength(1);
  });

  it("throws a 429 with retry-after on a configured call", async () => {
    const p = new MockProvider("mock", { failWith429OnCall: 1, retryAfterMs: 500 });
    await expect(p.chat(req)).rejects.toMatchObject({ status: 429, retryAfterMs: 500 });
  });
});

describe("withRetryAfter", () => {
  it("retries 429s and honors retry-after, then succeeds", async () => {
    const sleep = vi.fn(async () => {});
    let calls = 0;
    const result = await withRetryAfter(
      async () => {
        calls += 1;
        if (calls === 1) throw new ProviderHttpError(429, "limited", 250);
        return "ok";
      },
      { maxAttempts: 3, sleep },
    );
    expect(result).toBe("ok");
    expect(calls).toBe(2);
    expect(sleep).toHaveBeenCalledWith(250);
  });

  it("does not retry a NonReplayableCompletionError (would duplicate a mutation)", async () => {
    const fn = vi.fn(async () => {
      throw new NonReplayableCompletionError("partial stream");
    });
    await expect(
      withRetryAfter(fn, { maxAttempts: 3, sleep: async () => {} }),
    ).rejects.toBeInstanceOf(NonReplayableCompletionError);
    expect(fn).toHaveBeenCalledTimes(1);
  });
});

describe("OpenAICompatibleAdapter", () => {
  it("posts to /v1/chat/completions and parses usage", async () => {
    const fetchImpl: FetchImpl = async (_url, _init) => ({
      status: 200,
      headers: { get: () => null },
      json: async () => ({
        model: "local-model",
        choices: [{ message: { content: "answer" } }],
        usage: { prompt_tokens: 4, completion_tokens: 2 },
      }),
    });
    const cfg: ProviderConfig = { id: "ollama", baseUrl: "http://localhost:11434", models: ["local-model"] };
    const a = new OpenAICompatibleAdapter("ollama", cfg, fetchImpl);
    const c = await a.chat(req);
    expect(c.content).toBe("answer");
    expect(c.promptTokens).toBe(4);
  });
});

describe("StickyRouter", () => {
  const providers: ProviderConfig[] = [
    { id: "local", baseUrl: "http://localhost:11434", models: ["m"] },
    { id: "cloud", baseUrl: "https://api.example.com", models: ["m"] },
  ];

  it("binds a character to the primary provider and stays sticky", () => {
    const r = new StickyRouter(providers, undefined);
    const a = r.routeFor("char-1");
    expect(a.id).toBe("local");
    expect(r.routeFor("char-1").id).toBe("local");
  });

  it("can bind a character to an owned fallback provider", () => {
    const r = new StickyRouter(providers, undefined);
    r.bind("char-2", "cloud");
    expect(r.routeFor("char-2").id).toBe("cloud");
  });
});
