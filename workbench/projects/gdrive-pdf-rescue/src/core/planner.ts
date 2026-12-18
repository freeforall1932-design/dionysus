/**
 * Page planning.
 *
 * "Capture whatever the DOM currently shows" is why every older variant of this
 * script silently produced short PDFs: Google virtualises long documents, so far
 * pages are unmounted and never rasterised. The planner builds the complete
 * page list up front from three independent signals (toolbar total, page
 * placeholders, discovered rasters) and merges duplicates by page identity.
 *
 * It also records each page's geometry. Those CSS sizes are the ground truth for
 * page aspect ratio — used to (a) distrust rasters whose aspect ratio does not
 * match the page box, and (b) synthesise page boxes for pages we must revisit
 * later.
 */

import type { PageCandidate, PagePlan } from "../types/contracts";

export interface PlanInput {
  candidates: PageCandidate[];
  pageElements: HTMLElement[];
  expectedPages?: number | null;
}

function numeric(value: unknown): number {
  return typeof value === "number" && Number.isFinite(value) ? value : 0;
}

/** Read the CSS size as an axis-aligned box, undoing a pure 90° rotation. */
export function readPageBox(element: HTMLElement): { width: number; height: number; rotation: number } {
  const rect = element.getBoundingClientRect();
  const transform = getComputedStyle(element).transform;
  let rotation = 0;
  const match = transform.match(/matrix\(\s*([-\d.e]+),\s*([-\d.e]+)/);
  if (match) {
    const a = Number.parseFloat(match[1]!);
    const b = Number.parseFloat(match[2]!);
    const degrees = ((Math.round((Math.atan2(b, a) * 180) / Math.PI / 90) * 90) % 360 + 360) % 360;
    rotation = degrees;
  }
  const width = numeric(rect.width);
  const height = numeric(rect.height);
  if (rotation === 90 || rotation === 270) {
    // The rendered box is already rotated; the page's own aspect ratio is the
    // transpose. Keeping both lets the capture step validate rasters either way.
    return { width: height, height: width, rotation };
  }
  return { width, height, rotation };
}

/**
 * Merge every signal into one ordered page list.
 *
 * `expectedPages` wins when it is larger than what we can see, because the
 * toolbar is authoritative and the DOM is partial.
 */
export function buildPagePlan({ candidates, pageElements, expectedPages = null }: PlanInput): PagePlan[] {
  const byPage = new Map<number, PagePlan>();
  const unnumbered: PagePlan[] = [];

  const pageBoxes = new Map<number, HTMLElement>();
  pageElements.forEach((element, index) => {
    const pageNumber = readPageNumberFromElement(element, index + 1);
    if (pageNumber !== null && !pageBoxes.has(pageNumber)) pageBoxes.set(pageNumber, element);
  });

  for (const candidate of candidates) {
    const pageNumber = candidate.pageNumber;
    if (pageNumber === null) {
      unnumbered.push({
        index: 0,
        pageNumber: null,
        cssWidth: candidate.width,
        cssHeight: candidate.height,
        viewBox: null,
        rotation: 0,
        candidate,
        synthetic: false,
      });
      continue;
    }
    const element = pageBoxes.get(pageNumber) ?? null;
    const box = element ? readPageBox(element) : null;
    byPage.set(pageNumber, {
      index: 0,
      pageNumber,
      cssWidth: box?.width || candidate.width,
      cssHeight: box?.height || candidate.height,
      viewBox: null,
      rotation: box?.rotation || 0,
      candidate,
      synthetic: false,
    });
  }

  // Placeholders with no raster yet are still real pages to visit.
  for (const [pageNumber, element] of pageBoxes) {
    if (byPage.has(pageNumber)) continue;
    const box = readPageBox(element);
    byPage.set(pageNumber, {
      index: 0,
      pageNumber,
      cssWidth: box.width,
      cssHeight: box.height,
      viewBox: null,
      rotation: box.rotation,
      candidate: null,
      synthetic: true,
    });
  }

  const total = Math.max(expectedPages ?? 0, byPage.size, 0);
  const highest = byPage.size > 0 ? Math.max(...byPage.keys()) : 0;
  const inferredTotal = Math.max(total, highest);
  if (inferredTotal > byPage.size) {
    // A page we know exists but whose node is virtualised out. Geometry is
    // borrowed from the nearest known page and corrected at capture time.
    const reference =
      byPage.get(1) ?? byPage.values().next().value ?? null;
    for (let pageNumber = 1; pageNumber <= inferredTotal; pageNumber += 1) {
      if (byPage.has(pageNumber)) continue;
      byPage.set(pageNumber, {
        index: 0,
        pageNumber,
        cssWidth: reference?.cssWidth || 0,
        cssHeight: reference?.cssHeight || 0,
        viewBox: null,
        rotation: reference?.rotation || 0,
        candidate: null,
        synthetic: true,
      });
    }
  }

  const plans = [...byPage.values()].sort((a, b) => (a.pageNumber ?? 0) - (b.pageNumber ?? 0));
  // Append any unnumbered survivors after numbered pages, in DOM order.
  const knownAspect = plans.find((plan) => plan.cssWidth > 0 && plan.cssHeight > 0);
  for (const extra of unnumbered) {
    plans.push({
      ...extra,
      cssWidth: extra.cssWidth || knownAspect?.cssWidth || 0,
      cssHeight: extra.cssHeight || knownAspect?.cssHeight || 0,
    });
  }
  plans.forEach((plan, index) => {
    plan.index = index;
  });
  return plans;
}

function readPageNumberFromElement(element: HTMLElement, fallback: number): number | null {
  for (const attribute of ["data-page-number", "data-page-index", "data-page"]) {
    const raw = element.getAttribute(attribute);
    if (raw && /^\d+$/.test(raw.trim())) {
      const value = Number.parseInt(raw.trim(), 10);
      if (value > 0) return value;
    }
  }
  const label = element.getAttribute("aria-label");
  if (label) {
    const match = label.match(/\b(?:page|halaman|seite|página|pagina)\s*(\d+)\b/i);
    if (match) return Number.parseInt(match[1]!, 10);
  }
  // A page node list is in document order: its index is a sound page number when
  // the viewer exposes no explicit one.
  return fallback;
}

/**
 * Aspect-ratio sanity check used before trusting a raster: a raster whose
 * aspect ratio is far from the page box is page chrome (a logo, an ad, a
 * thumbnail), not the page.
 */
export function aspectMatches(
  rasterWidth: number,
  rasterHeight: number,
  cssWidth: number,
  cssHeight: number,
  tolerance = 0.18,
): boolean {
  if (!(rasterWidth > 0 && rasterHeight > 0 && cssWidth > 0 && cssHeight > 0)) return true;
  const raster = rasterWidth / rasterHeight;
  const css = cssWidth / cssHeight;
  const direct = Math.abs(raster - css) / css;
  const rotated = Math.abs(raster - 1 / css) / (1 / css);
  return Math.min(direct, rotated) <= tolerance;
}
