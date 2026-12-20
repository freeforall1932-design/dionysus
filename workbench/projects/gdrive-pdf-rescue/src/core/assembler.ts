/**
 * PDF assembly.
 *
 * Page geometry comes from the viewer (see `pixels.ts`), not from the raster
 * pixel count, so prints come out at the document's real paper size. Images are
 * encoded as JPEG at a chosen quality (default 0.85) and inserted with a MEDIUM
 * compression hint; that is 20-50x smaller than the `toDataURL("image/jpeg", 1.0)`
 * calls the original scripts used, at no visible cost.
 *
 * Searchable text is written with text rendering mode 3 (invisible) before the
 * image, so the image paints over it: selection and Ctrl+F work, the page looks
 * exactly like the source.
 */

import { jsPDF } from "jspdf";
import type { CapturedPage, ImageFormat, TextItem, TextMode } from "../types/contracts";
import { fitRect } from "./pixels";

export interface PdfPageInput {
  page: CapturedPage;
  pageWidth: number;
  pageHeight: number;
  text?: TextItem[] | null;
}

export interface PdfBuildOptions {
  imageFormat?: ImageFormat;
  imageQuality?: number;
  textMode?: TextMode;
  /** Document metadata, taken from the viewer's own title. */
  title?: string;
  subject?: string;
  creator?: string;
  onPage?: (index: number, total: number) => void;
}

function toDataUrl(page: CapturedPage, format: ImageFormat, quality: number): string {
  const mime = format === "png" ? "image/png" : "image/jpeg";
  // jsPDF accepts a canvas directly for PNG, but a data URL keeps both formats
  // on one code path and is measurably faster in WebView for JPEG.
  return page.canvas.toDataURL(mime, format === "png" ? undefined : quality);
}

/** Draw one page's invisible text layer. Coordinates are already in points. */
function paintText(pdf: jsPDF, items: TextItem[] | null | undefined, visible: boolean): void {
  if (!items || items.length === 0) return;
  pdf.setTextColor(0, 0, 0);
  for (const item of items) {
    const size = Math.max(1, item.fontSize);
    pdf.setFontSize(size);
    try {
      if (visible) {
        pdf.text(item.text, item.x, item.y, { baseline: "alphabetic" });
      } else {
        pdf.text(item.text, item.x, item.y, { renderingMode: "invisible", baseline: "alphabetic" });
      }
    } catch {
      // Older jsPDF builds have no renderingMode option; skip the text rather
      // than fail the whole rescue over a cosmetic feature.
    }
  }
}

export interface PdfBuilder {
  addPage: (input: PdfPageInput) => void;
  finish: () => Uint8Array;
  pageCount: () => number;
}

/**
 * Streaming builder: each page is encoded and appended immediately, and the
 * canvas is released by the caller afterwards, so peak memory stays at roughly
 * one page rather than the whole document.
 */
export function createPdfBuilder(options: PdfBuildOptions = {}): PdfBuilder {
  const { imageFormat = "jpeg", imageQuality = 0.85, textMode = "invisible", title, subject, creator } = options;
  let pdf: jsPDF | null = null;
  let count = 0;

  return {
    addPage({ page, pageWidth, pageHeight, text }: PdfPageInput) {
      const orientation = pageWidth >= pageHeight ? "landscape" : "portrait";
      if (!pdf) {
        pdf = new jsPDF({
          unit: "pt",
          format: [pageWidth, pageHeight],
          orientation,
          compress: true,
          hotfixes: ["px_scaling"],
        });
        if (title) pdf.setProperties({ title, subject: subject ?? title, creator: creator ?? "gdrive-pdf-rescue" });
      } else {
        pdf.addPage([pageWidth, pageHeight], orientation);
      }

      const rect = fitRect(page.width, page.height, pageWidth, pageHeight);
      if (textMode === "invisible") paintText(pdf, text, false);

      const dataUrl = toDataUrl(page, imageFormat, imageQuality);
      pdf.addImage(
        dataUrl,
        imageFormat === "png" ? "PNG" : "JPEG",
        rect.x,
        rect.y,
        rect.width,
        rect.height,
        `p${count}`,
        imageFormat === "png" ? "SLOW" : "MEDIUM",
      );

      if (textMode === "visible") paintText(pdf, text, true);
      count += 1;
      options.onPage?.(count, count);
    },
    finish(): Uint8Array {
      if (!pdf) throw new Error("No pages were added to the PDF");
      const arrayBuffer = pdf.output("arraybuffer") as ArrayBuffer;
      return new Uint8Array(arrayBuffer);
    },
    pageCount() {
      return count;
    },
  };
}

/** One-shot convenience wrapper (kept for tests and small documents). */
export function buildPdf(pages: PdfPageInput[], options: PdfBuildOptions = {}): Uint8Array {
  const builder = createPdfBuilder(options);
  for (const page of pages) builder.addPage(page);
  return builder.finish();
}

/** Single-page PDF, used by image output and by tests. */
export function buildSinglePagePdf(page: PdfPageInput, options: PdfBuildOptions = {}): Uint8Array {
  return buildPdf([page], options);
}
