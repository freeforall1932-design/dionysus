/**
 * Page scanning.
 *
 * Every source project in this engine's lineage shared one weakness: it walked
 * `document.getElementsByTagName("img")` and took anything whose `src` began
 * with `blob:`. That sweeps in toolbar icons, profile pictures and page
 * thumbnails, and it silently misses pages the viewer virtualises away.
 *
 * This scanner is stricter and virtualisation-aware:
 *  1. only Google-owned blob URLs,
 *  2. only images big enough to be a rendered page (or an explicit page node),
 *  3. deduplicated by page identity (page number > container > src), so a page
 *     that re-renders at a new blob URL is still one page,
 *  4. ordered by document position, never by discovery order,
 *  5. lazily resolved: a page node with no raster yet is still a candidate.
 */

import {
  MIN_PAGE_EDGE,
  PAGE_CONTAINER_SELECTORS,
  PAGE_IMAGE_PREFIX,
  isGoogleBlobUrl,
} from "../config/targets";
import type { PageCandidate, ScanOptions } from "../types/contracts";

const PAGE_CONTAINER_SELECTOR = PAGE_CONTAINER_SELECTORS.join(", ");

function numeric(value: unknown): number {
  return typeof value === "number" && Number.isFinite(value) ? value : 0;
}

function documentOrderKey(element: Element): number[] {
  const path: number[] = [];
  let node: Element | null = element;
  while (node?.parentElement) {
    path.unshift(Array.prototype.indexOf.call(node.parentElement.children, node));
    node = node.parentElement;
  }
  return path;
}

/** Compare two elements by document position without relying on compareDocumentPosition. */
export function compareDocumentOrder(a: Element, b: Element): number {
  if (a === b) return 0;
  const pa = documentOrderKey(a);
  const pb = documentOrderKey(b);
  const length = Math.min(pa.length, pb.length);
  for (let index = 0; index < length; index += 1) {
    if (pa[index] !== pb[index]) return pa[index]! - pb[index]!;
  }
  return pa.length - pb.length;
}

function readPageNumber(element: Element | null): number | null {
  if (!element) return null;
  let node: Element | null = element;
  for (let depth = 0; node && depth < 6; depth += 1) {
    for (const attribute of ["data-page-number", "data-page-index", "data-page"]) {
      const raw = node.getAttribute(attribute);
      if (raw && /^\d+$/.test(raw.trim())) {
        const value = Number.parseInt(raw.trim(), 10);
        if (value > 0) return value;
      }
    }
    const label = node.getAttribute("aria-label");
    if (label) {
      const match = label.match(/\b(?:page|halaman|seite|página|pagina)\s*(\d+)\b/i);
      if (match) {
        const value = Number.parseInt(match[1]!, 10);
        if (value > 0) return value;
      }
    }
    // A page container is usually a painted surface, not a wrapper: stop early
    // once the node covers a page-sized area, so we do not borrow a neighbour's
    // page number from a shared scroll parent.
    const rect = typeof node.getBoundingClientRect === "function" ? node.getBoundingClientRect() : null;
    if (rect && rect.height > window.innerHeight * 1.2) return null;
    node = node.parentElement;
  }
  return null;
}

function isPageSized(element: HTMLImageElement, minWidth: number, minHeight: number): boolean {
  const naturalWidth = numeric(element.naturalWidth);
  const naturalHeight = numeric(element.naturalHeight);
  if (naturalWidth && naturalHeight) {
    return naturalWidth >= minWidth && naturalHeight >= minHeight;
  }
  const rect = typeof element.getBoundingClientRect === "function" ? element.getBoundingClientRect() : null;
  const shownWidth = numeric(rect?.width);
  const shownHeight = numeric(rect?.height);
  // Viewer placeholders reserve the page box before the raster arrives.
  return shownWidth >= minWidth && shownHeight >= minHeight;
}

function closestPageContainer(element: Element | null): Element | null {
  if (!element) return null;
  try {
    return element.closest(PAGE_CONTAINER_SELECTOR);
  } catch {
    return null;
  }
}

function containerIdentity(element: Element, index: Map<Element, number>): string {
  if (!index.has(element)) index.set(element, index.size + 1);
  return `container:${index.get(element)}`;
}

export interface ScanResult {
  candidates: PageCandidate[];
  /** Page numbers discovered from page nodes, including ones with no raster yet. */
  knownPageNumbers: number[];
}

export function scanViewerPages(
  options: ScanOptions = {},
  containerIds: Map<Element, number> = new Map(),
): ScanResult {
  const root = options.root ?? (typeof document !== "undefined" ? document : null);
  const prefixes = options.prefixes ?? [PAGE_IMAGE_PREFIX];
  const minWidth = options.minWidth ?? MIN_PAGE_EDGE;
  const minHeight = options.minHeight ?? MIN_PAGE_EDGE;
  const mustBeInMain = options.mustBeInMain ?? false;

  if (!root || typeof root.querySelectorAll !== "function") {
    return { candidates: [], knownPageNumbers: [] };
  }

  const images = Array.from(root.querySelectorAll("img")) as HTMLImageElement[];
  const byKey = new Map<string, PageCandidate>();
  const knownPageNumbers = new Set<number>();

  for (const img of images) {
    const src = img.currentSrc || img.src || "";
    const googleBlob = isGoogleBlobUrl(src);
    if (prefixes.length > 0 && !googleBlob && !prefixes.some((prefix) => src.startsWith(prefix))) {
      continue;
    }
    if (mustBeInMain && !img.closest('[role="main"]')) continue;

    const pageContainer = closestPageContainer(img);
    const pageNumber = readPageNumber(pageContainer) ?? readPageNumber(img);
    if (pageNumber !== null) knownPageNumbers.add(pageNumber);

    if (!isPageSized(img, minWidth, minHeight)) continue;

    const key =
      pageNumber !== null
        ? `page:${pageNumber}`
        : pageContainer
          ? containerIdentity(pageContainer, containerIds)
          : src
            ? `src:${src}`
            : `element:${containerIds.size + 1}`;

    const candidate: PageCandidate = {
      key,
      pageNumber,
      src,
      width: numeric(img.naturalWidth),
      height: numeric(img.naturalHeight),
      element: img,
    };

    const existing = byKey.get(key);
    // Keep the sharper raster, but remember the newest element so capture reads
    // a live node (Drive replaces blob URLs when a page re-renders).
    if (!existing || candidate.width * candidate.height >= existing.width * existing.height) {
      byKey.set(key, candidate);
    } else {
      existing.element = img;
    }
  }

  const candidates = Array.from(byKey.values()).sort((a, b) => {
    if (a.pageNumber !== null && b.pageNumber !== null) return a.pageNumber - b.pageNumber;
    if (a.pageNumber !== null) return -1;
    if (b.pageNumber !== null) return 1;
    const elementA = a.element;
    const elementB = b.element;
    if (elementA && elementB) return compareDocumentOrder(elementA, elementB);
    return 0;
  });

  return { candidates, knownPageNumbers: Array.from(knownPageNumbers).sort((a, b) => a - b) };
}

/** Backwards-friendly helper: just the page images, in reading order. */
export function scanForPageImages(options: ScanOptions = {}): HTMLImageElement[] {
  return scanViewerPages(options)
    .candidates.map((candidate) => candidate.element)
    .filter((element): element is HTMLImageElement => Boolean(element));
}

/**
 * Every page *placeholder* in document order, whether or not it has a raster.
 * This is what lets the engine build a full plan for a virtualised document:
 * virtual scroll bars know how many pages exist, the raster only appears once a
 * page is near the viewport.
 */
export function scanPageNodes(options: ScanOptions = {}): HTMLElement[] {
  const root = options.root ?? (typeof document !== "undefined" ? document : null);
  if (!root || typeof root.querySelectorAll !== "function") return [];
  let nodes: Element[];
  try {
    nodes = Array.from(root.querySelectorAll(PAGE_CONTAINER_SELECTOR));
  } catch {
    return [];
  }
  return nodes.filter((element): element is HTMLElement => {
    if (!(element instanceof HTMLElement)) return false;
    const rect = element.getBoundingClientRect();
    if (rect.width < MIN_PAGE_EDGE * 0.4 || rect.height < MIN_PAGE_EDGE * 0.4) return false;
    // Page nodes are unique per page: a node nested inside another page node is
    // page chrome (a link layer, a canvas wrapper), not a page.
    const parent = closestPageContainer(element.parentElement);
    return !parent || parent === element;
  });
}
