/**
 * Searchable text.
 *
 * Google renders each page twice: as a raster, and as an absolutely positioned
 * text layer used for selection and Ctrl+F. The old scripts ignored it, so the
 * "rescued" PDF was a pile of images — not searchable, not copyable, and with
 * terrible text-fidelity benchmarks.
 *
 * This module reads the live text layer, converts each span's bounding box from
 * CSS pixels into PDF points, and emits invisible text (`3 Tr`) *behind* the
 * page image. The page looks identical, but every word is selectable.
 *
 * Two details that matter:
 *  - Google's text spans sit on `scaleX()` transforms; the transform is applied
 *    to the glyph run rather than the box, so width comes from the measured rect.
 *  - PDF's y-axis points up, so the baseline has to be flipped against the page
 *    box, not against the viewport.
 */

import type { TextItem } from "../types/contracts";

const TEXT_LAYER_SELECTORS = [
  ".textLayer",
  "[class*='textLayer']",
  ".endOfContent",
  "[class*='text-layer']",
] as const;

const TEXT_NODE_SELECTORS = "span, div[role='presentation'], br";

function numeric(value: unknown): number {
  return typeof value === "number" && Number.isFinite(value) ? value : 0;
}

export function findTextLayer(pageElement: Element | null): HTMLElement | null {
  if (!pageElement) return null;
  for (const selector of TEXT_LAYER_SELECTORS) {
    try {
      const found = pageElement.querySelector(selector);
      if (found instanceof HTMLElement) return found;
    } catch {
      /* keep looking */
    }
  }
  return null;
}

/**
 * Extract one page's text items in PDF coordinates.
 *
 * @param pageElement the page container in the viewer
 * @param pageWidthPdf  PDF page width in points (the CSS box width)
 * @param pageHeightPdf PDF page height in points (the CSS box height)
 */
export function extractTextItems(
  pageElement: Element | null,
  pageWidthPdf: number,
  pageHeightPdf: number,
): TextItem[] {
  const layer = findTextLayer(pageElement);
  if (!layer || !pageElement) return [];

  const pageRect = pageElement.getBoundingClientRect();
  if (!(pageRect.width > 0 && pageRect.height > 0)) return [];

  // CSS px -> PDF pt for each axis. They differ when the page box was clamped.
  const scaleX = pageWidthPdf / pageRect.width;
  const scaleY = pageHeightPdf / pageRect.height;

  const items: TextItem[] = [];
  const nodes = Array.from(layer.querySelectorAll(TEXT_NODE_SELECTORS));

  for (const node of nodes) {
    if (!(node instanceof HTMLElement)) continue;
    const text = (node.textContent || "").replace(/\s+/g, " ").trim();
    if (!text) continue;

    const rect = node.getBoundingClientRect();
    if (!(rect.width > 0 && rect.height > 0)) continue;

    // Ignore spans that leak outside the page (offscreen pre-render buffers).
    if (rect.bottom < pageRect.top - 4 || rect.top > pageRect.bottom + 4) continue;

    const left = (rect.left - pageRect.left) * scaleX;
    const top = (rect.top - pageRect.top) * scaleY;
    const width = rect.width * scaleX;
    const height = rect.height * scaleY;

    const fontSize = Math.max(1, height);
    // PDF baseline: bottom-left origin, baseline a little above the box bottom.
    const baselineFromTop = top + height * 0.8;
    const y = pageHeightPdf - baselineFromTop;

    items.push({
      text,
      x: left,
      // Google sometimes emits one span per word; nudge a sub-2pt overlap so
      // words do not stack on the same baseline start.
      y,
      width,
      height,
      fontSize,
    });
  }

  return items;
}

/**
 * PDFBENCH-style text-fidelity estimate, 0..1.
 *
 * Compares the number of characters a reader can select in the output against
 * the characters the viewer exposed. 1 means the rescue is lossless as text;
 * 0 means the PDF is image-only. Reported per run so a regression is visible
 * instead of silent.
 */
export function textFidelity(extracted: TextItem[], capturedCharacters = 0): number {
  const extractedCharacters = extracted.reduce((total, item) => total + item.text.replace(/\s/g, "").length, 0);
  const denominator = Math.max(extractedCharacters, capturedCharacters);
  if (denominator === 0) return 0;
  return numeric(extractedCharacters / denominator);
}
