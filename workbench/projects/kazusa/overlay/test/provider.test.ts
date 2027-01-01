import { describe, it, expect, vi } from "vitest";
import {
  MockProvider,
  OpenAICompatibleAdapter,
  ProviderHttpError,
  NonReplayableCompletionError,
  parseRetryAfterMs,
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

  it("retries 503s as well as 429s", async () => {
    let calls = 0;
    const result = await withRetryAfter(
      async () => {
        calls += 1;
        if (calls === 1) throw new ProviderHttpError(503, "unavailable", 100);
        return "ok";
      },
      { maxAttempts: 3, sleep: async () => {} },
    );
    expect(result).toBe("ok");
    expect(calls).toBe(2);
  });
});

describe("parseRetryAfterMs", () => {
  it("parses seconds and HTTP-dates, never NaN", () => {
    expect(parseRetryAfterMs("2")).toBe(2000);
    expect(parseRetryAfterMs(null)).toBeUndefined();
    expect(parseRetryAfterMs("garbage")).toBeUndefined();
    const future = new Date(Date.now() + 60_000).toUTCString();
    const ms = parseRetryAfterMs(future);
    expect(ms).toBeGreaterThan(50_000);
    expect(ms).toBeLessThanOrEqual(60_000);
  });
});

describe("OpenAICompatibleAdapter", () => {
  it("times out with a 408 when the provider hangs", async () => {
    const hanging: FetchImpl = (_url, init) =>
      new Promise((_resolve, reject) => {
        init.signal?.addEventListener("abort", () => reject(new Error("aborted")));
      });
    const cfg: ProviderConfig = { id: "slow", baseUrl: "http://slow.example", models: ["m"] };
    const a = new OpenAICompatibleAdapter("slow", cfg, hanging, { timeoutMs: 20 });
    await expect(a.chat(req)).rejects.toMatchObject({ status: 408 });
  });

  it("surfaces 503 as a retryable ProviderHttpError with Retry-After", async () => {
    const unavailable: FetchImpl = async () => ({
      status: 503,
      headers: { get: (n: string) => (n === "retry-after" ? "2" : null) },
      json: async () => ({}),
    });
    const cfg: ProviderConfig = { id: "busy", baseUrl: "http://busy.example", models: ["m"] };
    const a = new OpenAICompatibleAdapter("busy", cfg, unavailable);
    await expect(a.chat(req)).rejects.toMatchObject({ status: 503, retryAfterMs: 2000 });
  });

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
  const stubFetch: FetchImpl = async () => ({
    status: 200,
    headers: { get: () => null },
    json: async () => ({
      model: "m",
      choices: [{ message: { content: "ok" } }],
      usage: { prompt_tokens: 1, completion_tokens: 1 },
    }),
  });

  it("requires a fetchImpl (no silent MockProvider)", () => {
    // @ts-expect-error — deliberately missing fetchImpl
    expect(() => new StickyRouter(providers)).toThrow(/fetchImpl/);
  });

  it("binds a character to the primary provider and stays sticky", () => {
    const r = new StickyRouter(providers, stubFetch);
    const a = r.routeFor("char-1");
    expect(a.id).toBe("local");
    expect(r.routeFor("char-1").id).toBe("local");
  });

  it("can bind a character to an owned fallback provider", () => {
    const r = new StickyRouter(providers, stubFetch);
    r.bind("char-2", "cloud");
    expect(r.routeFor("char-2").id).toBe("cloud");
  });

  it("fails over to the next provider on 429/5xx", async () => {
    const flaky: FetchImpl = async (url) => {
      if (url.includes("localhost")) {
        return { status: 429, headers: { get: () => "1" }, json: async () => ({}) };
      }
      return {
        status: 200,
        headers: { get: () => null },
        json: async () => ({
          model: "m",
          choices: [{ message: { content: "from-cloud" } }],
          usage: { prompt_tokens: 1, completion_tokens: 1 },
        }),
      };
    };
    const r = new StickyRouter(providers, flaky);
    const c = await r.chat("char-1", req);
    expect(c.content).toBe("from-cloud");
  });

  it("fails over on 500 and reports the last error when all providers fail", async () => {
    const allDown: FetchImpl = async () => ({
      status: 500,
      headers: { get: () => null },
      json: async () => ({}),
    });
    const r = new StickyRouter(providers, allDown);
    await expect(r.chat("char-1", req)).rejects.toMatchObject({ status: 500 });
  });

  it("does not fail over a hard 400 (a bad request is not a provider fault)", async () => {
    let calls = 0;
    const badRequest: FetchImpl = async () => {
      calls += 1;
      return { status: 400, headers: { get: () => null }, json: async () => ({}) };
    };
    const r = new StickyRouter(providers, badRequest);
    await expect(r.chat("char-1", req)).rejects.toMatchObject({ status: 400 });
    expect(calls).toBe(1);
  });

  it("unbind returns a failed-over character to the primary", () => {
    const r = new StickyRouter(providers, stubFetch);
    r.bind("char-1", "cloud");
    expect(r.routeFor("char-1").id).toBe("cloud");
    r.unbind("char-1");
    expect(r.routeFor("char-1").id).toBe("local");
  });

  it("prefers the sticky provider even when it is not first in the list", async () => {
    const seen: string[] = [];
    const track: FetchImpl = async (url) => {
      seen.push(url);
      return {
        status: 200,
        headers: { get: () => null },
        json: async () => ({
          model: "m",
          choices: [{ message: { content: "ok" } }],
          usage: { prompt_tokens: 1, completion_tokens: 1 },
        }),
      };
    };
    const r = new StickyRouter(providers, track);
    r.bind("char-2", "cloud");
    await r.chat("char-2", req);
    expect(seen).toHaveLength(1);
    expect(seen[0]).toContain("api.example.com");
  });

  it("never fails over a NonReplayableCompletionError", async () => {
    const partial: FetchImpl = async () => {
      throw new NonReplayableCompletionError("partial stream");
    };
    const r = new StickyRouter(providers, partial);
    await expect(r.chat("char-1", req)).rejects.toBeInstanceOf(NonReplayableCompletionError);
  });
});
