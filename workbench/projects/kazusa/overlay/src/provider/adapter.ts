/**
 * Provider abstraction for the overlay.
 *
 * Kazusa discovers OpenAI-compatible endpoints and binds a saved key to the
 * exact saved address (providers/custom.ts). We mirror that shape with a
 * `ProviderAdapter` interface plus an `OpenAICompatibleAdapter` that performs
 * real HTTP via an injected `fetchImpl` (so tests stay hermetic) and a
 * `MockProvider` for unit tests with no network or keys.
 *
 * Guardrail (research 2026-12-24): a request that fails mid-stream must NOT be
 * replayed on another credential, or it can duplicate world mutations. We model
 * this with `NonReplayableCompletionError` and a `withRetryAfter` wrapper that
 * only retries idempotent 429s, never a partially returned completion.
 */

import type {
  ChatCompletion,
  ChatCompletionRequest,
  ProviderConfig,
} from "../types.ts";

export type FetchImpl = (
  url: string,
  init: {
    method: string;
    headers: Record<string, string>;
    body: string;
    signal?: AbortSignal;
  },
) => Promise<{
  status: number;
  headers: { get(name: string): string | null };
  json(): Promise<unknown>;
}>;

/** Parse a Retry-After header (seconds or HTTP-date) to milliseconds. */
export function parseRetryAfterMs(header: string | null): number | undefined {
  if (!header) return undefined;
  const text = header.trim();
  const secs = Number(text);
  if (Number.isFinite(secs)) return Math.max(0, secs * 1000);
  const when = Date.parse(text);
  if (Number.isNaN(when)) return undefined;
  return Math.max(0, when - Date.now());
}

export interface ProviderAdapter {
  readonly id: string;
  chat(req: ChatCompletionRequest): Promise<ChatCompletion>;
}

/** Thrown when an in-flight completion failed and must be abandoned, not retried. */
export class NonReplayableCompletionError extends Error {
  constructor(message: string) {
    super(message);
    this.name = "NonReplayableCompletionError";
  }
}

export class ProviderHttpError extends Error {
  constructor(
    public readonly status: number,
    message: string,
    public readonly retryAfterMs?: number,
  ) {
    super(message);
    this.name = "ProviderHttpError";
  }
}

/** A configurable in-memory provider for tests. No network, no keys. */
export class MockProvider implements ProviderAdapter {
  private readonly requests: ChatCompletionRequest[] = [];

  constructor(
    readonly id: string,
    private readonly opts: {
      readonly content?: string;
      /** When > 0, the Nth call (1-indexed) fails with a 429 + Retry-After. */
      readonly failWith429OnCall?: number;
      readonly retryAfterMs?: number;
      readonly latencyMs?: number;
    } = {},
  ) {}

  recordedRequests(): readonly ChatCompletionRequest[] {
    return this.requests;
  }

  async chat(req: ChatCompletionRequest): Promise<ChatCompletion> {
    this.requests.push(req);
    const callNumber = this.requests.length;
    if (this.opts.latencyMs) {
      await new Promise((r) => setTimeout(r, this.opts.latencyMs));
    }
    if (
      this.opts.failWith429OnCall &&
      callNumber === this.opts.failWith429OnCall
    ) {
      throw new ProviderHttpError(
        429,
        "rate limited (mock)",
        this.opts.retryAfterMs ?? 1000,
      );
    }
    const content = this.opts.content ?? `echo:${req.messages.at(-1)?.content ?? ""}`;
    const prompt = req.messages.map((m) => m.content).join("\n").length;
    return {
      model: req.model,
      content,
      promptTokens: Math.ceil(prompt / 4),
      completionTokens: Math.ceil(content.length / 4),
    };
  }
}

/** Real OpenAI-compatible adapter. `fetchImpl` is injected for testability. */
export class OpenAICompatibleAdapter implements ProviderAdapter {
  constructor(
    readonly id: string,
    private readonly config: ProviderConfig,
    private readonly fetchImpl: FetchImpl,
    private readonly opts: { readonly timeoutMs?: number } = {},
  ) {}

  async chat(req: ChatCompletionRequest): Promise<ChatCompletion> {
    const path = this.config.chatPath ?? "/v1/chat/completions";
    const url = `${this.config.baseUrl.replace(/\/$/, "")}${path.startsWith("/") ? path : `/${path}`}`;
    const headers: Record<string, string> = {
      "content-type": "application/json",
    };
    if (this.config.apiKey) {
      headers["authorization"] = `Bearer ${this.config.apiKey}`;
    }
    const timeoutMs = this.opts.timeoutMs ?? 60_000;
    const controller = new AbortController();
    const timer = setTimeout(() => controller.abort(), timeoutMs);
    let res;
    try {
      res = await this.fetchImpl(url, {
        method: "POST",
        headers,
        body: JSON.stringify({
          model: req.model,
          messages: req.messages,
          max_tokens: req.maxTokens,
          temperature: req.temperature,
          reasoning_effort: req.reasoningEffort,
        }),
        signal: controller.signal,
      });
    } catch (err) {
      if (controller.signal.aborted) {
        throw new ProviderHttpError(408, `provider timeout after ${timeoutMs}ms`);
      }
      throw err;
    } finally {
      clearTimeout(timer);
    }
    if (res.status === 429 || res.status === 503) {
      const retryAfterMs = parseRetryAfterMs(res.headers.get("retry-after"));
      throw new ProviderHttpError(res.status, "rate limited", retryAfterMs);
    }
    if (res.status >= 400) {
      throw new ProviderHttpError(res.status, `provider error ${res.status}`);
    }
    const data = (await res.json()) as {
      model?: string;
      choices?: { message?: { content?: string } }[];
      usage?: { prompt_tokens?: number; completion_tokens?: number };
    };
    const content = data.choices?.[0]?.message?.content ?? "";
    return {
      model: data.model ?? req.model,
      content,
      promptTokens: data.usage?.prompt_tokens ?? 0,
      completionTokens: data.usage?.completion_tokens ?? 0,
    };
  }
}

export interface RetryOptions {
  readonly maxAttempts?: number;
  /** Base backoff when no Retry-After header is present. */
  readonly baseBackoffMs?: number;
  readonly sleep?: (ms: number) => Promise<void>;
}

/**
 * Retries idempotent 429/503s honoring Retry-After. A `NonReplayableCompletionError`
 * is surfaced immediately and never retried: a partially returned completion is
 * abandoned so it cannot be duplicated on another credential.
 */
export async function withRetryAfter<T>(
  fn: () => Promise<T>,
  opts: RetryOptions = {},
): Promise<T> {
  const maxAttempts = opts.maxAttempts ?? 3;
  const base = opts.baseBackoffMs ?? 1000;
  const sleep = opts.sleep ?? ((ms: number) => new Promise((r) => setTimeout(r, ms)));
  let attempt = 0;
  for (;;) {
    try {
      return await fn();
    } catch (err) {
      if (err instanceof NonReplayableCompletionError) throw err;
      const http = err as ProviderHttpError;
      if (!(http instanceof ProviderHttpError) || (http.status !== 429 && http.status !== 503)) throw err;
      attempt += 1;
      if (attempt >= maxAttempts) throw err;
      const wait = http.retryAfterMs ?? base * 2 ** (attempt - 1);
      await sleep(Number.isFinite(wait) ? wait : base);
    }
  }
}
