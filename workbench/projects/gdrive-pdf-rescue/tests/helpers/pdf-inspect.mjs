/**
 * Read a generated PDF back with pdf.js and report what a user would experience:
 * page count, page sizes, selectable text, and whether each page actually has a
 * painted image. No system tools (no poppler/qpdf) are required.
 */
import { createRequire } from "node:module";

const require = createRequire(import.meta.url);

export async function inspectPdf(bytes) {
  const pdfjs = await import("pdfjs-dist/legacy/build/pdf.mjs");
  const document_ = await pdfjs.getDocument({
    data: new Uint8Array(bytes),
    useSystemFonts: false,
    disableFontFace: true,
    isEvalSupported: false,
  }).promise;

  const opNames = new Map(Object.entries(pdfjs.OPS).map(([name, code]) => [code, name]));
  const pages = [];

  for (let pageNumber = 1; pageNumber <= document_.numPages; pageNumber += 1) {
    const page = await document_.getPage(pageNumber);
    const viewport = page.getViewport({ scale: 1 });
    const text = await page.getTextContent();
    const operators = await page.getOperatorList();
    const ops = [...new Set(operators.fnArray)].map((code) => opNames.get(code) ?? String(code));
    pages.push({
      pageNumber,
      width: Math.round(viewport.width),
      height: Math.round(viewport.height),
      text: text.items.map((item) => item.str).join(" ").replace(/\s+/g, " ").trim(),
      textItemCount: text.items.length,
      paintsImage: ops.includes("paintImageXObject"),
      invisibleText: ops.includes("setTextRenderingMode"),
      ops,
    });
  }

  await document_.destroy();
  return { numPages: document_.numPages, pages };
}

/** Aspect-ratio comparison helper shared by the assertions. */
export function aspectClose(actual, expected, tolerance = 0.03) {
  if (!(actual > 0 && expected > 0)) return false;
  return Math.abs(actual - expected) / expected <= tolerance;
}
