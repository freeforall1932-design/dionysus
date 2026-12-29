/**
 * Core domain types for the Dionysus-side Kazusa overlay.
 *
 * These mirror the concepts found in the pinned Kazusa source
 * (clock/types.ts, perception/types.ts, context-engine/config.ts) but are
 * intentionally self-contained: they do NOT import `@kazusa/client` or
 * `openclaw/plugin-sdk`, so this overlay builds and tests in any environment
 * with the public npm registry (no upstream locked install required).
 *
 * Pinned Kazusa constants we align with (see research audits 2026-12-24):
 *   - PERCEPTION_CONFIG.maxConcurrentBrains = 16 (range 1..200)
 *   - AttentionAction = "STEER" | "QUEUE_NEXT" | "DEFER" | "IGNORE"
 *   - ClockSnapshot { simTime, speed, formatted, hold? }
 *   - context maxContextTokens = 64_000 (min 16_000); tailTokens = 6_000;
 *     decisionMaxTokens = 24_000
 */

export type SimTime = number; // simulation epoch, milliseconds

/** Mirrors Kazusa clock/types.ts ClockSnapshot (hold kept as a string tag). */
export interface ClockSnapshot {
  readonly simTime: SimTime;
  readonly speed: number;
  readonly formatted: string;
  readonly hold?: string;
}

/** Mirrors Kazusa perception/types.ts AttentionAction. */
export type AttentionAction = "STEER" | "QUEUE_NEXT" | "DEFER" | "IGNORE";

export interface AttentionDecision {
  readonly action: AttentionAction;
  readonly delayMs: number;
  /** How the decision was reached: automatic skips the model. */
  readonly source: "automatic" | "model" | "fallback";
  readonly note?: string;
}

export interface ChatMessage {
  readonly id: string;
  readonly chatId: string;
  /** True when a player (human) directly addressed the character. */
  readonly direct: boolean;
  readonly sender: string;
  readonly text: string;
  readonly simTime: SimTime;
}

export interface CharacterConfig {
  readonly id: string;
  readonly name: string;
  readonly isPlayer?: boolean;
  /** Smaller/local models for background NPCs; larger for the active cast. */
  readonly model?: string;
  readonly provider?: string;
  /** Background NPCs stay deterministic until directly engaged. */
  readonly background?: boolean;
}

export interface ActionProposal {
  readonly id: string;
  readonly characterId: string;
  /** A world mutation request, e.g. a tool call such as "send_message". */
  readonly tool: string;
  readonly args: Readonly<Record<string, unknown>>;
  readonly simTime: SimTime;
  /** Optional signature produced by the interaction-approval signer. */
  readonly signature?: string;
}

export type MutationStatus = "pending" | "applied" | "rejected";

export interface WorldMutation extends ActionProposal {
  status: MutationStatus;
  appliedAt?: SimTime;
  rejectReason?: string;
}

export interface ProviderConfig {
  readonly id: string;
  readonly baseUrl: string;
  readonly apiKey?: string;
  readonly models: readonly string[];
  /**
   * Path appended to baseUrl for chat completions. Defaults to
   * "/v1/chat/completions" (Ollama, KoboldCpp, OpenAI). Google's
   * OpenAI-compatible endpoint is served under ".../v1beta/openai", so its
   * preset sets this to "/chat/completions".
   */
  readonly chatPath?: string;
}

export interface ChatMessageRole {
  readonly role: "system" | "user" | "assistant";
  readonly content: string;
}

export interface ChatCompletionRequest {
  readonly model: string;
  readonly messages: readonly ChatMessageRole[];
  readonly maxTokens?: number;
  readonly temperature?: number;
  /**
   * Provider reasoning/thinking effort hint (e.g. Google's OpenAI-compatible
   * `reasoning_effort`: "minimal" | "low" | "medium" | "high" | "xhigh").
   * Omitted = provider default. For simulation turns, lower is usually
   * faster/cheaper; Helium defaults to high, which is slow for chat.
   */
  readonly reasoningEffort?: string;
}

export interface ChatCompletion {
  readonly model: string;
  readonly content: string;
  readonly promptTokens: number;
  readonly completionTokens: number;
}
