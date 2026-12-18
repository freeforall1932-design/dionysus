/**
 * Viewer introspection: page total, scroll container, zoom controls.
 *
 * Google ships at least three layouts and localises all of them:
 *  - drive.google.com PDF preview (`.ndfHFb-c4YZDc`, toolbar with page input)
 *  - docs.google.com preview (`#drive-viewer-toolbar-button`, same viewer shell)
 *  - the standalone Google document viewer / Classroom viewer (stacked page
 *    surfaces, `#zoomIn` / `#zoomOut` buttons)
 * Reading the total from the toolbar lets the engine refuse to save a partial
 * file instead of quietly handing back a PDF with pages missing.
 */

import { PAGE_CONTAINER_SELECTORS, VIEWER_ROOT_SELECTORS } from "../config/targets";
import type { ViewerInfo } from "../types/contracts";
import { composedTransform, rotationDegrees } from "./mathx";

const PAGE_INPUT_PATTERN = /^\d+$/;

function numeric(value: unknown): number {
  return typeof value === "number" && Number.isFinite(value) ? value : 0;
}

function numbersIn(text: string | null | undefined): number[] {
  if (!text) return [];
  return (String(text).match(/\d+/g) || [])
    .map((raw) => Number.parseInt(raw, 10))
    .filter((value) => Number.isFinite(value) && value > 0);
}

/**
 * Read "Page 3 of 12" from the toolbar input's accessible name.
 * Locale-independent on purpose: the largest number is the total in every
 * wording Google uses, so nothing here is English-specific.
 */
export function readPageCountFromToolbar(root: ParentNode | null = document): number | null {
  if (!root || typeof root.querySelectorAll !== "function") return null;
  const inputs = Array.from(root.querySelectorAll("input")) as HTMLInputElement[];
  let best: number | null = null;

  for (const input of inputs) {
    const value = (input.value || "").trim();
    if (!PAGE_INPUT_PATTERN.test(value)) continue;
    const current = Number.parseInt(value, 10);
    if (!Number.isFinite(current) || current < 1) continue;

    // aria-label first: "Page 3 of 12", "Halaman 3 dari 12", "Seite 3 von 12".
    const fromLabel = numbersIn(input.getAttribute("aria-label"));
    let total = fromLabel.length >= 2 ? Math.max(...fromLabel) : null;

    if (total === null) {
      // Fallback: a sibling "/ 12" node next to the input.
      let node: Element | null = input.parentElement;
      for (let depth = 0; node && depth < 3 && total === null; depth += 1) {
        const found = numbersIn(node.textContent);
        if (found.length > 0) {
          const candidate = Math.max(...found);
          if (candidate >= current) total = candidate;
        }
        node = node.parentElement;
      }
    }

    // A viewer that exposes a virtual scrollbar knows the total as well.
    if (total === null) {
      const owner =
        typeof input.closest === "function" ? input.closest("[data-total-pages], [data-page-count]") : null;
      const attribute =
        owner?.getAttribute("data-total-pages") || owner?.getAttribute("data-page-count") || null;
      if (attribute && /^\d+$/.test(attribute.trim())) total = Number.parseInt(attribute, 10);
    }

    if (total !== null && (best === null || total > best)) best = total;
  }

  return best;
}

/** Count page placeholders (works for virtualised viewers: nodes exist before rasters). */
export function readPageNodeCount(root: ParentNode | null = document): number {
  if (!root || typeof root.querySelectorAll !== "function") return 0;
  const selector = `${PAGE_CONTAINER_SELECTORS.join(", ")}, .ndfHFb-c4YZDc-Wrql6b-page`;
  let nodes: Element[] = [];
  try {
    nodes = Array.from(root.querySelectorAll(selector));
  } catch {
    return 0;
  }
  return nodes.filter((node) => {
    const rect = typeof node.getBoundingClientRect === "function" ? node.getBoundingClientRect() : null;
    return numeric(rect?.width) >= 120 && numeric(rect?.height) >= 120;
  }).length;
}

function isScrollable(element: Element | null): element is HTMLElement {
  if (!element || !(element instanceof HTMLElement)) return false;
  if (element.scrollHeight <= element.clientHeight + 2) return false;
  const style = getComputedStyle(element);
  return /auto|scroll|overlay/.test(style.overflowY);
}

/**
 * The scroll barrel of the viewer.
 *
 * Walks up from a page raster first (most reliable), then falls back to the
 * largest scrollable element inside the viewer shell, then the document.
 */
export function findScrollContainer(root: ParentNode | null = document): HTMLElement | null {
  const scope = root ?? document;
  const pageImage = (() => {
    if (typeof scope.querySelectorAll !== "function") return null;
    const images = Array.from(scope.querySelectorAll("img")) as HTMLImageElement[];
    return (
      images
        .filter((img) => /^blob:https:\/\//.test(img.src) && numeric(img.getBoundingClientRect().height) > 200)
        .sort((a, b) => numeric(b.naturalWidth) - numeric(a.naturalWidth))[0] ?? null
    );
  })();

  if (pageImage) {
    let node: Element | null = pageImage.parentElement;
    for (let depth = 0; node && depth < 20; depth += 1) {
      if (isScrollable(node)) return node;
      node = node.parentElement;
    }
  }

  const shell = VIEWER_ROOT_SELECTORS.map((selector) => {
    try {
      return (scope as ParentNode).querySelector(selector);
    } catch {
      return null;
    }
  }).find((element): element is Element => Boolean(element));

  const searchRoot = shell ?? scope;
  if (typeof searchRoot.querySelectorAll === "function") {
    const candidates = Array.from(searchRoot.querySelectorAll("div, main, section, article"))
      .filter((element): element is HTMLElement => isScrollable(element))
      .sort((a, b) => b.scrollHeight - a.scrollHeight);
    if (candidates[0]) return candidates[0];
  }

  if (typeof document !== "undefined" && document.scrollingElement instanceof HTMLElement) {
    return document.scrollingElement;
  }
  return null;
}

/** Rotation currently applied to the viewer, in degrees (0/90/180/270). */
export function readViewerRotation(pageElement: Element | null = null): number {
  if (pageElement) {
    const degrees = rotationDegrees(composedTransform(pageElement));
    if (degrees) return degrees;
  }
  const probe = PAGE_CONTAINER_SELECTORS.map((selector) => {
    try {
      return document.querySelector(selector);
    } catch {
      return null;
    }
  }).find((element): element is Element => Boolean(element));
  return probe ? rotationDegrees(composedTransform(probe)) : 0;
}

export function detectViewerKind(): ViewerInfo["kind"] {
  if (typeof document === "undefined") return "generic";
  if (document.documentElement.classList.contains("ndfHFb-c4YZDc")) return "drive-pdf";
  if (document.querySelector(".ndfHFb-c4YZDc, #drive-viewer-toolbar-button")) {
    return location.hostname === "docs.google.com" ? "docs-preview" : "drive-pdf";
  }
  if (document.querySelector("[role='main'] canvas, .drive-viewer-paginated-scroll-container")) {
    return "google-viewer";
  }
  return "generic";
}

export interface ViewerProbe {
  info: ViewerInfo;
  pageElements: HTMLElement[];
}

/** One pass: what viewer is this, how big is it, and what is it scrolled by? */
export function probeViewer(root: ParentNode | null = document): ViewerProbe {
  const scope = root ?? document;
  const pageElements: HTMLElement[] = [];
  if (scope && typeof scope.querySelectorAll === "function") {
    try {
      for (const node of Array.from(scope.querySelectorAll(PAGE_CONTAINER_SELECTORS.join(", ")))) {
        if (node instanceof HTMLElement) pageElements.push(node);
      }
    } catch {
      /* an unfamiliar selector is not fatal */
    }
  }

  const expectedPages = readPageCountFromToolbar(scope) ?? (readPageNodeCount(scope) || null);
  const info: ViewerInfo = {
    kind: detectViewerKind(),
    container: findScrollContainer(scope),
    pageElements: Math.max(pageElements.length, 0),
    scrollContainer: null,
    expectedPages,
    rawPdfReachable: false,
    docUrl: typeof location !== "undefined" ? location.href : "",
  };
  info.scrollContainer = info.container;
  return { info, pageElements };
}
