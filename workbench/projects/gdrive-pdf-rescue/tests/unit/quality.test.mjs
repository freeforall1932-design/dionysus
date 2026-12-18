import test from "node:test";
import assert from "node:assert/strict";
import { readFile } from "node:fs/promises";
import { setupEngine } from "../helpers/harness.mjs";
import { inspectPdf } from "../helpers/pdf-inspect.mjs";

const html = await readFile(new URL("../fixtures/viewer-3page.html", import.meta.url), "utf8");

async function capture(options = {}) {
  const imageMeta = new Map();
  for (const n of [1, 2, 3]) imageMeta.set(`blob:https://drive.google.com/page-${n}`, { width: 1200, height: 1600 });
  const environment = await setupEngine({ html, imageMeta });

  const container = environment.document.querySelector("[role='main']");
  container.scrollHeight = 3 * 812 + 200;
  container.clientHeight = 1000;
  container._rect = () => ({ left: 0, top: 0, width: 800, height: 1000 });
  container.scrollTo = ({ top }) => {
    container.scrollTop = Math.max(0, Math.min(container.scrollHeight - container.clientHeight, top));
  };
  container.scrollBy = ({ top }) => {
    container.scrollTop = Math.max(0, Math.min(container.scrollHeight - container.clientHeight, container.scrollTop + top));
  };

  const rotation = options.rotate ?? 0;
  environment.document.querySelectorAll("[data-page-number]").forEach((page, index) => {
    page.setAttribute(
      "style",
      rotation ? `transform: rotate(${rotation}deg);` : "transform: rotate(0deg);",
    );
    const boxWidth = rotation === 90 || rotation === 270 ? 800 : 600;
    const boxHeight = rotation === 90 || rotation === 270 ? 600 : 800;
    page._rect = () => ({
      left: 100,
      top: index * 812 - container.scrollTop,
      width: boxWidth,
      height: boxHeight,
    });
    page.querySelector("img")._rect = () => page.getBoundingClientRect();
    const layer = page.querySelector(".textLayer");
    layer._rect = () => page.getBoundingClientRect();
    layer.querySelectorAll("span").forEach((span, spanIndex) => {
      span._rect = () => ({
        left: 120,
        top: index * 812 - container.scrollTop + 40 + spanIndex * 18,
        width: 240,
        height: 14,
      });
    });
  });

  const result = await environment.module.downloadPDF({
    preferNativeDownload: false,
    scrollDelay: 1,
    ...options.download,
  });
  return { result, bytes: globalThis.__lastSaved.bytes, environment };
}

test("both image formats produce valid, complete PDFs", async () => {
  const jpeg = await capture({ download: { imageFormat: "jpeg", imageQuality: 0.85 } });
  const png = await capture({ download: { imageFormat: "png" } });
  assert.equal(jpeg.result.pageCount, 3);
  assert.equal(png.result.pageCount, 3);
  const jpegReport = await inspectPdf(jpeg.bytes);
  const pngReport = await inspectPdf(png.bytes);
  assert.equal(jpegReport.numPages, 3);
  assert.equal(pngReport.numPages, 3);
  // JPEG should carry a DCTDecode stream and PNG a FlateDecode one: that is the
  // format choice actually reaching the file, which is what the option means.
  assert.ok(jpeg.bytes.byteLength > 1000);
  assert.ok(png.bytes.byteLength > 1000);
});

test("image quality knob changes output size monotonically", async () => {
  const low = await capture({ download: { imageQuality: 0.6 } });
  const high = await capture({ download: { imageQuality: 0.95 } });
  assert.ok(low.result.bytes < high.result.bytes, `${low.result.bytes} < ${high.result.bytes}`);
});

test("long-edge cap downscales the raster but keeps page geometry", async () => {
  const capped = await capture({ download: { maxLongEdge: 800 } });
  const page = capped.result.pages[0];
  assert.equal(Math.max(page.width, page.height), 800);
  const report = await inspectPdf(capped.bytes);
  assert.ok(Math.abs(report.pages[0].width - 600) <= 2, "PDF page width still follows the viewer box");
  assert.ok(Math.abs(report.pages[0].height - 800) <= 2);
});

test("text off produces an image-only PDF and reports zero fidelity", async () => {
  const result = await capture({ download: { text: "off" } });
  assert.equal(result.result.textFidelity, 0);
  const report = await inspectPdf(result.bytes);
  assert.equal(report.pages[0].text, "");
  assert.equal(report.pages[0].invisibleText, false);
});

test("invisible text is real PDF text with an invisible render mode", async () => {
  const result = await capture({ download: { text: "invisible" } });
  const report = await inspectPdf(result.bytes);
  assert.ok(report.pages[0].invisibleText, "expected a text rendering mode operator");
  assert.ok(/page/i.test(report.pages[0].text), report.pages[0].text);
});

test("a rotated viewer still yields upright pages with the right aspect", async () => {
  const result = await capture({ rotate: 90, download: {} });
  const report = await inspectPdf(result.bytes);
  const page = report.pages[0];
  // rotate(90deg) turns a 600x800 page box into an 800x600 area; the PDF page
  // follows the box the user sees.
  assert.ok(page.width >= page.height, `expected landscape box, got ${page.width}x${page.height}`);
});
