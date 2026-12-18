/**
 * Virtual-scroll navigation.
 *
 * Google's viewers mount a page's raster only while it is near the viewport, so
 * a document of 200 pages has maybe four rasters in the DOM at any moment. Two
 * navigation modes cover every layout:
 *
 *  - `sweep()` walks the scroll barrel top to bottom and records every page it
 *    sees, keyed by page identity, so repeated visits do not duplicate pages.
 *  - `seek(index)` jumps to a page by estimate (page pitch x index), then
 *    corrects using the page box it finds, which is how pages that were never
 *    mounted get their turn.
 *
 * Both are abortable, both settle (wait for the raster to appear) instead of
 * sleeping a fixed guess, and neither depends on English UI text.
 */

import { sleep, throwIfAborted } from "./cancel";
import type { PageCandidate, PagePlan } from "../types/contracts";
import { scanViewerPages } from "./scanner";

export interface SweepOptions {
  container: HTMLElement;
  scrollDelay?: number;
  stepFactor?: number;
  settleChecks?: number;
  maxMs?: number;
  signal?: AbortSignal;
  root?: ParentNode | null;
  onProgress?: (info: { scrollTop: number; scrollHeight: number; found: number }) => void;
}

export interface SweepResult {
  candidates: PageCandidate[];
  knownPageNumbers: number[];
  scrollHeight: number;
}

/** Scroll delta that keeps some of the previous screen visible (a "page turn"). */
export function stepSize(clientHeight: number, scrollHeight: number, stepFactor = 0.8): number {
  const base = Math.max(80, Math.round(clientHeight * stepFactor));
  // Never step past the total content: a single huge jump makes WebView skip
  // the intermediate paints that realise pages.
  return Math.min(base, Math.max(120, Math.floor(scrollHeight / 6)));
}

async function scrollTo(container: HTMLElement, top: number, delay: number, signal?: AbortSignal): Promise<void> {
  container.scrollTo({ top, behavior: "auto" });
  await sleep(delay, signal);
}

/** Sweep the whole document once, returning every page identity seen. */
export async function sweep({
  container,
  scrollDelay = 260,
  stepFactor = 0.8,
  settleChecks = 3,
  maxMs = 240_000,
  signal,
  root,
  onProgress,
}: SweepOptions): Promise<SweepResult> {
  const merged = new Map<string, PageCandidate>();
  const pageNumbers = new Set<number>();
  const started = Date.now();

  const collect = () => {
    const { candidates, knownPageNumbers } = scanViewerPages({ root: root ?? document });
    for (const number of knownPageNumbers) pageNumbers.add(number);
    for (const candidate of candidates) {
      const existing = merged.get(candidate.key);
      if (!existing || candidate.width * candidate.height > existing.width * existing.height) {
        merged.set(candidate.key, candidate);
      }
    }
  };

  throwIfAborted(signal);
  await scrollTo(container, 0, scrollDelay, signal);
  collect();

  let stable = 0;
  let lastCount = merged.size;

  while (stable < settleChecks) {
    throwIfAborted(signal);
    if (Date.now() - started > maxMs) break;

    const atBottom = container.scrollTop + container.clientHeight >= container.scrollHeight - 4;
    if (!atBottom) {
      const step = stepSize(container.clientHeight, container.scrollHeight, stepFactor);
      container.scrollBy({ top: step, behavior: "auto" });
    }

    await sleep(scrollDelay, signal);
    collect();

    const count = merged.size;
    stable = atBottom && count === lastCount ? stable + 1 : 0;
    lastCount = count;
    onProgress?.({
      scrollTop: container.scrollTop,
      scrollHeight: container.scrollHeight,
      found: count,
    });
  }

  return {
    candidates: [...merged.values()],
    knownPageNumbers: [...pageNumbers].sort((a, b) => a - b),
    scrollHeight: container.scrollHeight,
  };
}

export interface SeekOptions {
  container: HTMLElement;
  plan: PagePlan;
  /** Estimated pitch (page height + gap) in CSS px, refined per seek. */
  pitch?: number;
  scrollDelay?: number;
  attempts?: number;
  signal?: AbortSignal;
  root?: ParentNode | null;
}

/**
 * Bring one planned page into view and wait for its raster.
 *
 * Returns the candidate when the page rasterised, or null when the page stayed
 * virtualised (the caller then reports it as degraded instead of dropping it).
 */
export async function seek({
  container,
  plan,
  pitch,
  scrollDelay = 260,
  attempts = 4,
  signal,
  root,
}: SeekOptions): Promise<PageCandidate | null> {
  throwIfAborted(signal);

  const findPage = (): PageCandidate | null => {
    const { candidates } = scanViewerPages({ root: root ?? document });
    if (plan.pageNumber !== null) {
      const match = candidates.find((candidate) => candidate.pageNumber === plan.pageNumber);
      if (match) return match;
    }
    // Pages without a number: fall back to index position among rasters.
    return candidates[plan.index] ?? null;
  };

  const immediate = findPage();
  if (immediate) {
    if (immediate.element) {
      try {
        immediate.element.scrollIntoView({ block: "center", inline: "center" });
      } catch {
        /* ignore */
      }
    }
    return immediate;
  }

  const pageHeight = plan.cssHeight > 0 ? plan.cssHeight : 0;
  const gap = 12;
  const estimatedPitch = pitch && pitch > 0 ? pitch : pageHeight > 0 ? pageHeight + gap : 0;

  for (let attempt = 0; attempt < attempts; attempt += 1) {
    throwIfAborted(signal);
    // Refine: on later attempts, derive the pitch from the scroll extent so a
    // document whose pages differ from the plan still lands in the right place.
    const perPage = container.scrollHeight / Math.max(1, planCountHint(plan));
    const targetPitch = Number.isFinite(perPage) && perPage > 0 ? perPage : estimatedPitch;
    const top = Math.max(0, Math.round(targetPitch * plan.index));
    container.scrollTo({ top, behavior: "auto" });
    await sleep(scrollDelay + attempt * 120, signal);

    const found = findPage();
    if (found) {
      if (found.element) {
        try {
          found.element.scrollIntoView({ block: "center", inline: "center" });
        } catch {
          /* ignore */
        }
        await sleep(Math.max(120, scrollDelay / 2), signal);
      }
      return found;
    }
  }

  return null;
}

function planCountHint(plan: PagePlan): number {
  // The plan's own index is zero-based; a page's pitch times its index is only
  // meaningful when we know how many pages there are. Use the plan index + 1 for
  // the first page so the divisor is never zero.
  return Math.max(1, plan.index + 1);
}
