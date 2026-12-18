/**
 * Text placement and page geometry helpers that the PDF writer needs.
 *
 * Page size policy: the PDF page is sized from the *CSS* box of the page in the
 * viewer (a real A4 page is 595x842 pt, so a PDF built this way prints at the
 * right physical size). Raster pixels are then mapped onto that box, which is
 * why a 1600 px capture no longer produces a 1600 pt-wide PDF.
 */

import type { PagePlan } from "../types/contracts";
import { roundTo } from "./mathx";

/** A4 portrait in points — Google's default paper for uploaded PDFs. */
export const A4_PORTRAIT = { width: 595.276, height: 841.89 };
/** Hard ceiling on a PDF page dimension; jsPDF rejects very large pages. */
export const MAX_PDF_POINTS = 14400;

export interface PageGeometry {
  /** PDF page width in points. */
  width: number;
  /** PDF page height in points. */
  height: number;
  /** True when the PDF page size came from a real page box (else A4 fallback). */
  fromViewer: boolean;
}

/**
 * Derive PDF page geometry from a plan.
 *
 * `fallback` is used when the plan has no box (a fully virtualised page that was
 * never laid out); the previous page's geometry is the best guess available.
 */
export function pageGeometry(plan: PagePlan, fallback?: PageGeometry | null): PageGeometry {
  let width = plan.cssWidth;
  let height = plan.cssHeight;

  // Views can report a huge scroll surface for an unknown page: bound it.
  if (width > MAX_PDF_POINTS || height > MAX_PDF_POINTS) {
    const scale = Math.min(MAX_PDF_POINTS / width, MAX_PDF_POINTS / height);
    width = width * scale;
    height = height * scale;
  }

  if (plan.viewBox && plan.viewBox.width > 0 && plan.viewBox.height > 0) {
    // Prefer the document's own coordinate space when the viewer exposes it.
    const scale = Math.min(width / plan.viewBox.width, height / plan.viewBox.height);
    if (Number.isFinite(scale) && scale > 0) {
      width = plan.viewBox.width * scale;
      height = plan.viewBox.height * scale;
    }
  }

  if (!(width > 1 && height > 1)) {
    if (fallback) return { ...fallback, fromViewer: false };
    return { width: A4_PORTRAIT.width, height: A4_PORTRAIT.height, fromViewer: false };
  }

  return { width: roundTo(width, 2), height: roundTo(height, 2), fromViewer: true };
}

/**
 * Fit a raster into a PDF page box, preserving aspect ratio and centring it.
 * Returns the draw rectangle in PDF points.
 */
export function fitRect(
  rasterWidth: number,
  rasterHeight: number,
  pageWidth: number,
  pageHeight: number,
): { x: number; y: number; width: number; height: number } {
  const rasterAspect = rasterWidth / rasterHeight;
  const pageAspect = pageWidth / pageHeight;
  let width = pageWidth;
  let height = pageHeight;
  if (rasterAspect > pageAspect) {
    height = pageWidth / rasterAspect;
  } else {
    width = pageHeight * rasterAspect;
  }
  return {
    x: (pageWidth - width) / 2,
    y: (pageHeight - height) / 2,
    width,
    height,
  };
}
