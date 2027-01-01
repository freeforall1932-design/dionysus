/**
 * Sticky provider routing.
 *
 * Research recommendation: when multiple explicitly authorized providers are
 * used, route per character/session (sticky) and honor Retry-After. Crucially,
 * a request that failed mid-completion is NEVER replayed on another credential
 * (that would duplicate a world mutation). The router therefore vets a failed
 * completion as abandoned, not reroutable.
 */

import {
  NonReplayableCompletionError,
  OpenAICompatibleAdapter,
  ProviderHttpError,
  type FetchImpl,
  type ProviderAdapter,
} from "./adapter.ts";
import type { ChatCompletion, ChatCompletionRequest, ProviderConfig } from "../types.ts";

export class StickyRouter {
  private readonly adapters = new Map<string, ProviderAdapter>();
  private readonly sticky = new Map<string, string>(); // characterId -> providerId
  private primaryId: string;

  constructor(
    private readonly providers: readonly ProviderConfig[],
    private readonly fetchImpl: FetchImpl,
  ) {
    if (providers.length === 0) {
      throw new Error("StickyRouter requires at least one provider");
    }
    if (!fetchImpl) {
      throw new Error(
        "StickyRouter requires a fetchImpl (real HTTP). " +
        "For offline tests, pass a stub fetchImpl — silent MockProviders " +
        "return echo text as if it were model output.",
      );
    }
    this.primaryId = providers[0]!.id;
    for (const p of providers) {
      this.adapters.set(p.id, new OpenAICompatibleAdapter(p.id, p, this.fetchImpl));
    }
  }

  /** Returns the provider a character should use, preferring a sticky binding. */
  routeFor(characterId: string): ProviderAdapter {
    const bound = this.sticky.get(characterId);
    if (bound && this.adapters.has(bound)) {
      return this.adapters.get(bound)!;
    }
    const primary = this.adapters.get(this.primaryId)!;
    this.sticky.set(characterId, this.primaryId);
    return primary;
  }

  /** Binds a character to a specific (owned) provider; used for fallback only. */
  bind(characterId: string, providerId: string): void {
    if (!this.adapters.has(providerId)) {
      throw new Error(`unknown provider: ${providerId}`);
    }
    this.sticky.set(characterId, providerId);
  }

  /**
   * Drops a character's sticky binding, so the next `routeFor` picks the
   * primary again. Without this, a character that failed over to the owned
   * cloud stays there for the life of the process — the Python adapter has
   * always been local-first again on a fresh session.
   */
  unbind(characterId: string): void {
    this.sticky.delete(characterId);
  }

  list(): readonly string[] {
    return [...this.adapters.keys()];
  }

  /**
   * Chat via the character's sticky provider, failing over to the next
   * provider (in configured order) on 429/5xx. A
   * `NonReplayableCompletionError` (partial completion) is never failed
   * over: it propagates immediately so the turn fails instead of
   * duplicating a world mutation on another credential.
   */
  async chat(characterId: string, req: ChatCompletionRequest): Promise<ChatCompletion> {
    const bound = this.routeFor(characterId);
    const order = [bound, ...[...this.adapters.values()].filter((a) => a.id !== bound.id)];
    let lastErr: unknown;
    for (const adapter of order) {
      try {
        return await adapter.chat(req);
      } catch (err) {
        if (err instanceof NonReplayableCompletionError) throw err;
        if (err instanceof ProviderHttpError && (err.status === 429 || err.status >= 500)) {
          lastErr = err;
          continue;
        }
        throw err;
      }
    }
    throw lastErr instanceof Error ? lastErr : new Error("all providers failed");
  }
}
