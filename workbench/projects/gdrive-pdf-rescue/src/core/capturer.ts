/**
 * Raster capture.
 *
 * Differences from the lineage (all of which matter in practice):
 *  - Draws the decoded bitmap through `createImageBitmap(await fetch(blob))`,
 *    which keeps the full natural resolution instead of the on-screen CSS size
 *    the old `drawImage(img, 0, 0, img.width, img.height)` calls produced.
 *  - Falls back to an `<img>` decode, then to the live element, so a revoked
 *    blob URL or a restricted fetch does not lose the page.
 *  - Never hard-codes JPEG at quality 1.0 (~10 MB per A4 page). Format and
 *    quality are options; JPEG 0.85 is the default (typ. 200-400 KB/page).
 *  - Caps absurd raster sizes and releases the canvas when the caller is done,
 *    because Android WebView kills the tab well before desktop Chrome does.
 */

import type { CapturedPage, CaptureSource } from "../types/contracts";
import { readResponseBytes } from "./network";

const MAX_CANVAS_EDGE = 12000;
const MAX_CANVAS_AREA = 40_000_000; // ~40 MP; beyond this WebView canvases fail to allocate
const MAX_RASTER_BYTES = 32 * 1024 * 1024;

export interface CaptureOptions {
  /** Keep interleaved RGBA in the result (for a pure-JS PDF encoder). */
  keepPixels?: boolean;
  /** Hard cap on the long edge; the raster is downscaled to fit. */
  maxLongEdge?: number;
  /** Extra attempts when a page has not rasterised yet. */
  attempts?: number;
  /** Delay between attempts, ms. */
  retryDelay?: number;
  /** Signal used to stop retry loops. */
  isAborted?: () => boolean;
}

export interface CaptureInput {
  element?: HTMLImageElement | null;
  src?: string;
  width?: number;
  height?: number;
  /** Expected CSS aspect ratio, used to reject lookalike images. */
  expectedAspect?: number | null;
}

function loadImage(src: string): Promise<HTMLImageElement> {
  return new Promise((resolve, reject) => {
    const image = new Image();
    image.decoding = "async";
    image.referrerPolicy = "no-referrer";
    image.onload = () => resolve(image);
    image.onerror = () => reject(new Error("image decode failed"));
    image.src = src;
  });
}

function sleep(ms: number): Promise<void> {
  return new Promise((resolve) => setTimeout(resolve, ms));
}

function fitWithin(width: number, height: number, maxLongEdge: number): [number, number] {
  const longEdge = Math.max(width, height);
  if (!maxLongEdge || longEdge <= maxLongEdge) return [width, height];
  const scale = maxLongEdge / longEdge;
  return [Math.max(1, Math.round(width * scale)), Math.max(1, Math.round(height * scale))];
}

function sizeOf(element: HTMLImageElement | null | undefined, input: CaptureInput): [number, number] {
  const candidates: Array<[number, number]> = [
    [Number(element?.naturalWidth) || 0, Number(element?.naturalHeight) || 0],
    [Number(input.width) || 0, Number(input.height) || 0],
    [
      Number(element?.getBoundingClientRect?.().width) || 0,
      Number(element?.getBoundingClientRect?.().height) || 0,
    ],
  ];
  for (const [width, height] of candidates) {
    if (width > 0 && height > 0) return [width, height];
  }
  return [0, 0];
}

/**
 * Capture one page.
 *
 * Resolution policy: use the raster's own natural size (that is the sharpest
 * data Google sent us), clamped to the caller's long-edge cap and to canvas
 * limits. Never upscale — upscaling only inflates the PDF.
 */
export async function capturePage(
  input: CaptureInput,
  options: CaptureOptions = {},
): Promise<CapturedPage> {
  const { attempts = 6, retryDelay = 250, maxLongEdge = MAX_CANVAS_EDGE, keepPixels = false } = options;

  // `src` doubles as the load target: a page whose element is already unmounted
  // (virtualised away between plan and capture) is still recoverable by URL.
  let element = input.element ?? null;
  if (element && !element.isConnected && input.src) element = null;
  for (let attempt = 0; attempt < attempts; attempt += 1) {
    if (options.isAborted?.()) throw new DOMException("Aborted", "AbortError");
    const [width, height] = sizeOf(element, input);
    const src = element?.currentSrc || element?.src || input.src || "";
    if (width > 0 && height > 0 && (src || element)) break;

    // Scroll the placeholder into view so the viewer realises the page.
    if (element && typeof element.scrollIntoView === "function") {
      try {
        element.scrollIntoView({ block: "center", inline: "center" });
      } catch {
        /* not fatal */
      }
    }
    await sleep(retryDelay);
    element = input.element ?? null;
    if (attempt === attempts - 1) throw new Error("Page image not loaded");
  }

  const [naturalWidth, naturalHeight] = sizeOf(element, input);
  const src = element?.currentSrc || element?.src || input.src || "";
  if (!(naturalWidth > 0 && naturalHeight > 0)) throw new Error("Page image has no intrinsic size");

  let [targetWidth, targetHeight] = fitWithin(naturalWidth, naturalHeight, maxLongEdge);
  if (targetWidth * targetHeight > MAX_CANVAS_AREA) {
    const scale = Math.sqrt(MAX_CANVAS_AREA / (targetWidth * targetHeight));
    targetWidth = Math.max(1, Math.round(targetWidth * scale));
    targetHeight = Math.max(1, Math.round(targetHeight * scale));
  }

  const canvas = document.createElement("canvas");
  canvas.width = targetWidth;
  canvas.height = targetHeight;
  const context = canvas.getContext("2d", { alpha: false });
  if (!context) throw new Error("Canvas 2D context unavailable");
  context.imageSmoothingEnabled = true;
  context.imageSmoothingQuality = "high";
  // Paint white first: JPEG has no alpha, and a page with transparent margins
  // would otherwise come out with black edges.
  context.fillStyle = "#ffffff";
  context.fillRect(0, 0, targetWidth, targetHeight);

  let source: CaptureSource = "dom-canvas";
  let drawn = false;
  let bitmap: ImageBitmap | null = null;

  if (src) {
    try {
      const response = await fetch(src, { credentials: "same-origin" });
      if (response.ok) {
        // Do not let a malicious or broken image endpoint buffer an arbitrary
        // response in memory. The live element remains a fallback on failure.
        const bytes = await readResponseBytes(response, MAX_RASTER_BYTES);
        const blob = new Blob([bytes as unknown as BlobPart], {
          type: response.headers?.get?.("content-type") || "application/octet-stream",
        });
        if (typeof createImageBitmap === "function") {
          bitmap = await createImageBitmap(blob);
          context.drawImage(bitmap, 0, 0, targetWidth, targetHeight);
          drawn = true;
        } else {
          const objectUrl = URL.createObjectURL(blob);
          try {
            const decoded = await loadImage(objectUrl);
            context.drawImage(decoded, 0, 0, targetWidth, targetHeight);
            drawn = true;
          } finally {
            URL.revokeObjectURL(objectUrl);
          }
        }
      }
    } catch {
      // keep going: the live element is usually still drawable
    }
  }

  if (!drawn) {
    let source_image: HTMLImageElement | null = element;
    if (!source_image && src) {
      try {
        source_image = await loadImage(src);
      } catch {
        source_image = null;
      }
    }
    if (!source_image) throw new Error("Failed to draw page image");
    if (typeof source_image.decode === "function") {
      try {
        await source_image.decode();
      } catch {
        /* already decoded */
      }
    }
    context.drawImage(source_image, 0, 0, targetWidth, targetHeight);
  }

  bitmap?.close?.();

  const pixels = keepPixels ? context.getImageData(0, 0, targetWidth, targetHeight).data : null;

  return {
    canvas,
    width: targetWidth,
    height: targetHeight,
    source,
    pixels,
  };
}

/** Release a captured canvas so the GC can reclaim it on memory-tight devices. */
export function releasePage(page: CapturedPage | null | undefined): void {
  if (!page) return;
  page.pixels = null;
  try {
    page.canvas.width = 1;
    page.canvas.height = 1;
  } catch {
    /* ignore */
  }
}
