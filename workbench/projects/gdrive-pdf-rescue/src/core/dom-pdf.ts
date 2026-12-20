/**
 * Capture straight from the viewer's DOM canvas, when the viewer paints with a
 * real <canvas> instead of an <img> (Google's newer PDF viewer and several
 * embedded viewers do). This keeps the pixels the browser itself rasterised,
 * avoiding a second decode and the memory spike that comes with it.
 */

import type { CapturedPage } from "../types/contracts";

export interface CanvasCaptureOptions {
  maxLongEdge?: number;
  /** CSS size of the page box, used to upscale the bitmap to the on-screen size. */
  cssWidth?: number;
  cssHeight?: number;
  keepPixels?: boolean;
}

export function canvasArea(canvas: HTMLCanvasElement): number {
  return (canvas.width || 0) * (canvas.height || 0);
}

/** Pick the largest canvas inside a page node or the viewer's main region. */
export function findPageCanvas(root: ParentNode | null = document): HTMLCanvasElement | null {
  if (!root || typeof root.querySelectorAll !== "function") return null;
  const canvases = Array.from(root.querySelectorAll("canvas")) as HTMLCanvasElement[];
  return canvases.sort((a, b) => canvasArea(b) - canvasArea(a))[0] ?? null;
}

/**
 * Copy a canvas-encoded page.
 *
 * The viewer may paint at devicePixelRatio or at a reduced "backing store"
 * scale. We honour the larger of the two so text stays sharp, but never
 * upscale beyond 2x the CSS box (that adds bytes without adding detail).
 */
export function captureCanvasPage(
  canvas: HTMLCanvasElement,
  options: CanvasCaptureOptions = {},
): CapturedPage {
  const { maxLongEdge = 12000, cssWidth = 0, cssHeight = 0, keepPixels = false } = options;
  const width = canvas.width;
  const height = canvas.height;
  if (!(width > 0 && height > 0)) throw new Error("Page canvas is empty");

  const targetLongEdge = Math.min(maxLongEdge, Math.max(width, height) * 1.5);
  const scale = Math.min(1, targetLongEdge / Math.max(width, height));
  const outputWidth = Math.max(1, Math.round(width * scale));
  const outputHeight = Math.max(1, Math.round(height * scale));

  const output = document.createElement("canvas");
  output.width = outputWidth;
  output.height = outputHeight;
  const context = output.getContext("2d", { alpha: false });
  if (!context) throw new Error("Canvas 2D context unavailable");
  context.fillStyle = "#ffffff";
  context.fillRect(0, 0, outputWidth, outputHeight);
  context.imageSmoothingEnabled = true;
  context.imageSmoothingQuality = "high";
  context.drawImage(canvas, 0, 0, outputWidth, outputHeight);

  return {
    canvas: output,
    width: outputWidth,
    height: outputHeight,
    source: "dom-canvas",
    pixels: keepPixels ? context.getImageData(0, 0, outputWidth, outputHeight).data : null,
  };
}

/** True when a DOM canvas covers roughly the page box (i.e. it *is* the page). */
export function canvasCoversPage(
  canvas: HTMLCanvasElement,
  cssWidth: number,
  cssHeight: number,
): boolean {
  if (!(cssWidth > 0 && cssHeight > 0)) return canvasArea(canvas) > 0;
  const rect = canvas.getBoundingClientRect();
  const coveredWidth = rect.width / cssWidth;
  const coveredHeight = rect.height / cssHeight;
  return coveredWidth > 0.75 && coveredHeight > 0.75;
}
