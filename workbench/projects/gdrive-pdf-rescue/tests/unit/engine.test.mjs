import test from "node:test";
import assert from "node:assert/strict";
import { readFile } from "node:fs/promises";
import { setupEngine } from "../helpers/harness.mjs";
import { inspectPdf, aspectClose } from "../helpers/pdf-inspect.mjs";

const FIXTURES = new URL("../fixtures/", import.meta.url);

/** Page boxes are 600x800 CSS px, rasters 1200x1600 (2x), stacked 800px apart. */
const PAGE = { cssWidth: 600, cssHeight: 800, rasterWidth: 1200, rasterHeight: 1600, pitch: 812 };

const blob = (index) => `blob:https://drive.google.com/page-${index}`;

async function makeViewer({ pages = 3, pageNumbers = null } = {}) {
  const html = await readFile(new URL("viewer-3page.html", FIXTURES), "utf8");
  const numbers = pageNumbers ?? Array.from({ length: pages }, (_, index) => index + 1);
  const imageMeta = new Map();
  // Rewrite the fixture's page count/ids to match `pages`.
  const pageBlocks = numbers
    .map(
      (number) =>
        `<div data-page-number="${number}" style="transform: rotate(0deg);"><img src="${blob(number)}" /><div class="textLayer"><span>Page ${number} heading</span><span>Page ${number} body text</span></div></div>`,
    )
    .join("");
  const patched = html
    .replace(/<input aria-label="[^"]*" value="1" \/>/, `<input aria-label="Page 1 of ${numbers.length}" value="1" />`)
    .replace(/<div role="main"[\s\S]*?<\/div>\s*<\/div>\s*<\/body>/, `<div role="main" class="viewer-scroll bar" style="overflow-y: auto;">${pageBlocks}</div></div></body>`);

  for (const number of numbers) {
    imageMeta.set(blob(number), { width: PAGE.rasterWidth, height: PAGE.rasterHeight });
  }

  const environment = await setupEngine({ html: patched, imageMeta });
  shapeViewer(environment);
  return environment;
}

/**
 * Give the fake document the geometry a real viewer would have: a scrolling
 * barrel, stacked page boxes, and per-element rects derived from position.
 */
function shapeViewer({ document }) {
  const container = document.querySelector("[role='main']");
  const pages = document.querySelectorAll("[data-page-number]");
  const height = pages.length * PAGE.pitch + 200;

  container.scrollHeight = height;
  container.clientHeight = 1000;
  container.scrollTop = 0;
  container._rect = () => ({ left: 0, top: 0, width: PAGE.cssWidth + 200, height: 1000 });
  container.scrollTo = ({ top }) => {
    container.scrollTop = Math.max(0, Math.min(height - container.clientHeight, top));
  };
  container.scrollBy = ({ top }) => {
    container.scrollTop = Math.max(0, Math.min(height - container.clientHeight, container.scrollTop + top));
  };

  pages.forEach((page, index) => {
    const top = index * PAGE.pitch - 0; // page tops in scroll coordinates
    page._rect = () => ({
      left: 100,
      top: top - container.scrollTop,
      width: PAGE.cssWidth,
      height: PAGE.cssHeight,
    });
    const image = page.querySelector("img");
    image._rect = () => page.getBoundingClientRect();
    const layer = page.querySelector(".textLayer");
    layer._rect = () => page.getBoundingClientRect();
    // Text spans sit inside the page box in a real viewer.
    layer.querySelectorAll("span").forEach((span, spanIndex) => {
      span._rect = () => ({
        left: 120,
        top: top - container.scrollTop + 40 + spanIndex * 18,
        width: 240,
        height: 14,
      });
    });
  });
}

test("engine captures every page and produces a real PDF with searchable text", async () => {
  const environment = await makeViewer({ pages: 3 });
  const { module } = environment;
  const result = await module.downloadPDF({ preferNativeDownload: false, scrollDelay: 1 });
  assert.equal(result.pageCount, 3);
  assert.equal(result.degradedPages, 0);
  assert.equal(result.filename, "Lecture 3.pdf");
  assert.equal(result.transport, "anchor-download");
  const saved = globalThis.__lastSaved;
  const bytes = saved?.bytes ?? null;
  assert.ok(bytes && bytes.byteLength > 5000, "expected a PDF of real size");
  assert.ok(result.textFidelity > 0, `text fidelity should be reported, got ${result.textFidelity}`);

  const report = await inspectPdf(bytes);
  assert.equal(report.numPages, 3);
  for (const page of report.pages) {
    assert.ok(page.paintsImage, `page ${page.pageNumber} should paint an image`);
    assert.ok(page.text.includes("Page"), `page ${page.pageNumber} should carry selectable text`);
  }
});

test("PDF page size follows the viewer page box, not the pixel count", async () => {
  const environment = await makeViewer({ pages: 3 });
  const result = await environment.module.downloadPDF({ preferNativeDownload: false, scrollDelay: 1 });
  const report = await inspectPdf(globalThis.__lastSaved.bytes);
  const page = report.pages[0];
  assert.ok(
    aspectClose(page.width / page.height, PAGE.cssWidth / PAGE.cssHeight),
    `aspect ${page.width}x${page.height} should match ${PAGE.cssWidth}x${PAGE.cssHeight}`,
  );
  assert.ok(page.width <= PAGE.cssWidth + 2, `page width ${page.width} should not use raster pixels as points`);
  assert.equal(result.pageCount, report.numPages);
});

test("detects a truncated capture instead of saving a partial file", async () => {
  const environment = await makeViewer({ pages: 3 });
  // Claim 5 pages in the toolbar while only 3 exist: the engine must refuse.
  environment.document.querySelector("input").setAttribute("aria-label", "Page 1 of 5");
  await assert.rejects(
    () => environment.module.downloadPDF({ preferNativeDownload: false, scrollDelay: 1 }),
    (error) => {
      assert.equal(error.code, "INCOMPLETE_CAPTURE");
      return true;
    },
  );
});

test("page range and stride select the requested pages only", async () => {
  const environment = await makeViewer({ pages: 4 });
  const result = await environment.module.downloadPDF({
    preferNativeDownload: false,
    pages: [2, 4],
    scrollDelay: 1,
  });
  assert.equal(result.pageCount, 2);
  const report = await inspectPdf(globalThis.__lastSaved.bytes);
  assert.equal(report.numPages, 2);
  assert.ok(report.pages[0].text.includes("Page 2"));
  assert.ok(report.pages[1].text.includes("Page 4"));
});

test("stride is applied to the document before an explicit page filter", async () => {
  const environment = await makeViewer({ pages: 4 });
  const result = await environment.module.downloadPDF({
    preferNativeDownload: false,
    pages: [1, 3],
    pageStride: 2,
    scrollDelay: 1,
  });
  assert.deepEqual(result.pages.map((page) => page.pageNumber), [1, 3]);
});

test("cleanup restores the viewer's original scroll position", async () => {
  const environment = await makeViewer({ pages: 3 });
  const container = environment.document.querySelector("[role='main']");
  container.scrollTop = 500;
  await environment.module.downloadPDF({ preferNativeDownload: false, scrollDelay: 1 });
  assert.equal(container.scrollTop, 500);
});

test("inspectViewer reports what the engine can see", async () => {
  const environment = await makeViewer({ pages: 3 });
  const info = environment.module.inspectViewer(environment.document);
  assert.equal(info.expectedPages, 3);
  assert.equal(info.renderedPages, 3);
  assert.equal(info.scrollContainer, true);
});
