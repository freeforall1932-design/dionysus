import { describe, it, expect } from "vitest";
import {
  GOOGLE_DEFAULT_MODEL,
  createGoogleAdapter,
  googleProviderConfig,
  resolveGoogleApiKey,
} from "../src/provider/google.ts";
import type { FetchImpl } from "../src/provider/adapter.ts";
import type { ChatCompletionRequest } from "../src/types.ts";

const req: ChatCompletionRequest = {
  model: GOOGLE_DEFAULT_MODEL,
  messages: [{ role: "user", content: "hello" }],
};

describe("googleProviderConfig", () => {
  it("defaults to gemini-helium on Google's OpenAI-compatible endpoint", () => {
    const cfg = googleProviderConfig({ env: { GEMINI_API_KEY: "test-key" } });
    expect(cfg.id).toBe("google");
    expect(cfg.baseUrl).toBe("https://generativelanguage.googleapis.com/v1beta/openai");
    expect(cfg.models).toEqual(["gemini-helium"]);
    expect(cfg.chatPath).toBe("/chat/completions");
  });

  it("reads GEMINI_API_KEY, then GOOGLE_API_KEY, and throws when unset", () => {
    expect(resolveGoogleApiKey({ env: { GOOGLE_API_KEY: "g" } })).toBe("g");
    expect(
      resolveGoogleApiKey({ env: { GEMINI_API_KEY: "a", GOOGLE_API_KEY: "b" } }),
    ).toBe("a");
    expect(() => resolveGoogleApiKey({ env: {} })).toThrow(/GEMINI_API_KEY/);
  });
});

describe("createGoogleAdapter", () => {
  it("posts to /v1beta/openai/chat/completions with a Bearer key (mock fetch, no network)", async () => {
    let seenUrl = "";
    let seenAuth = "";
    let seenModel = "";
    const fetchImpl: FetchImpl = async (url, init) => {
      seenUrl = url;
      seenAuth = init.headers["authorization"] ?? "";
      seenModel = (JSON.parse(init.body) as { model: string }).model;
      return {
        status: 200,
        headers: { get: () => null },
        json: async () => ({
          model: "gemini-helium",
          choices: [{ message: { content: "hi from helium" } }],
          usage: { prompt_tokens: 3, completion_tokens: 4 },
        }),
      };
    };
    const adapter = createGoogleAdapter(fetchImpl, { env: { GEMINI_API_KEY: "secret-key" } });
    const completion = await adapter.chat(req);
    expect(seenUrl).toBe(
      "https://generativelanguage.googleapis.com/v1beta/openai/chat/completions",
    );
    expect(seenAuth).toBe("Bearer secret-key");
    expect(seenModel).toBe("gemini-helium");
    expect(completion.content).toBe("hi from helium");
  });
});
