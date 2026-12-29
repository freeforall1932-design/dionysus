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
  MockProvider,
  OpenAICompatibleAdapter,
  type FetchImpl,
  type ProviderAdapter,
} from "./adapter.ts";
import type { ProviderConfig } from "../types.ts";

export class StickyRouter {
  private readonly adapters = new Map<string, ProviderAdapter>();
  private readonly sticky = new Map<string, string>(); // characterId -> providerId
  private primaryId: string;

  constructor(
    private readonly providers: readonly ProviderConfig[],
    private readonly fetchImpl?: FetchImpl,
  ) {
    if (providers.length === 0) {
      throw new Error("StickyRouter requires at least one provider");
    }
    this.primaryId = providers[0]!.id;
    for (const p of providers) {
      this.adapters.set(
        p.id,
        this.fetchImpl
          ? new OpenAICompatibleAdapter(p.id, p, this.fetchImpl)
          : new MockProvider(p.id),
      );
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

  list(): readonly string[] {
    return [...this.adapters.keys()];
  }
}
