/**
 * Google AI Studio / Gemini API preset (hosted primary inference).
 *
 * Rationale (owner decision, 2026-12-29): no spare GPU hardware is available
 * for a local engine, and a small local model is a visible quality step down
 * from the free live Kazusa demo (Gemma 4 31B via an OpenRouter/OpenRP route).
 * The primary inference path is therefore ONE owned Google AI Studio project
 * on the free tier, using Google's OpenAI-compatible endpoint — which our
 * existing adapter already speaks.
 *
 * Defaults:
 *   - Model: `gemini-helium` — Google's recommended model for high-volume
 *     workloads, available on the free tier.
 *   - Fast alternative: `gemini-3.5-flash-lite` (fastest; minimal thinking by
 *     default) for high-throughput turns where latency matters more.
 *
 * Guardrails (research 2026-12-24, binding):
 *   - ONE project / ONE key. Google limits are per project+model+tier; the
 *     numbers shown in AI Studio for your project are authoritative. Never
 *     pool keys or rotate accounts to multiply quota.
 *   - Honor 429 / Retry-After (see withRetryAfter); a failed mid-completion is
 *     abandoned, never replayed on another credential.
 *   - Free-tier content may be used by Google to improve its products — do
 *     not send secrets or private/sensitive content on the free tier.
 *   - Keys come from the environment (GEMINI_API_KEY / GOOGLE_API_KEY) and
 *     are never committed to Git.
 *
 * KoboldCpp remains an optional offline/dev fallback behind the same
 * ProviderAdapter interface (small local model, slow turns) — not primary.
 */

import type { ProviderConfig } from "../types.ts";
import { OpenAICompatibleAdapter, type FetchImpl } from "./adapter.ts";

export const GOOGLE_OPENAI_BASE_URL =
  "https://generativelanguage.googleapis.com/v1beta/openai";

/** Google's recommended high-volume model; available on the free tier. */
export const GOOGLE_DEFAULT_MODEL = "gemini-helium";

/** Fastest free-tier option for latency-sensitive, high-throughput turns. */
export const GOOGLE_FAST_MODEL = "gemini-3.5-flash-lite";

export interface GoogleProviderOptions {
  readonly apiKey?: string;
  readonly model?: string;
  /** Environment source for the key; defaults to process.env. */
  readonly env?: Readonly<Record<string, string | undefined>>;
}

export function resolveGoogleApiKey(opts: GoogleProviderOptions = {}): string {
  const env = opts.env ?? process.env;
  const key = opts.apiKey ?? env.GEMINI_API_KEY ?? env.GOOGLE_API_KEY;
  if (!key) {
    throw new Error(
      "Google API key not set. Create one in Google AI Studio and export GEMINI_API_KEY (never commit it).",
    );
  }
  return key;
}

export function googleProviderConfig(
  opts: GoogleProviderOptions = {},
): ProviderConfig {
  const model = opts.model ?? GOOGLE_DEFAULT_MODEL;
  return {
    id: "google",
    baseUrl: GOOGLE_OPENAI_BASE_URL,
    apiKey: resolveGoogleApiKey(opts),
    models: [model],
    // Served at POST /v1beta/openai/chat/completions — i.e. "/chat/completions"
    // relative to the ".../v1beta/openai" base URL above.
    chatPath: "/chat/completions",
  };
}

export function createGoogleAdapter(
  fetchImpl: FetchImpl,
  opts: GoogleProviderOptions = {},
): OpenAICompatibleAdapter {
  const config = googleProviderConfig(opts);
  return new OpenAICompatibleAdapter(config.id, config, fetchImpl);
}
