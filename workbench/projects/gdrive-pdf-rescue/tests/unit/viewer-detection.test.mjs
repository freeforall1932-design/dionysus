import test from "node:test";
import assert from "node:assert/strict";
import { readFile } from "node:fs/promises";
import { build } from "esbuild";
import { setupEngine } from "../helpers/harness.mjs";

async function load(entry) {
  const result = await build({
    entryPoints: [entry],
    bundle: true,
    write: false,
    format: "esm",
    platform: "neutral",
    logLevel: "silent",
  });
  return import(`data:text/javascript;base64,${Buffer.from(result.outputFiles[0].text).toString("base64")}`);
}

const targets = await load("src/config/targets.ts");
const viewer = await load("src/core/viewer.ts");
const planner = await load("src/core/planner.ts");
const panel = await load("src/ui/panel.ts");

const html = await readFile(new URL("../fixtures/viewer-3page.html", import.meta.url), "utf8");
const imageMeta = new Map([1, 2, 3].map((n) => [`blob:https://drive.google.com/page-${n}`, { width: 1200, height: 1600 }]));

test("target checks reject non-Google blob URLs and unrelated hosts", () => {
  assert.equal(targets.isGoogleBlobUrl("blob:https://drive.google.com/abc"), true);
  assert.equal(targets.isGoogleBlobUrl("blob:https://evil.example/abc"), false);
  assert.equal(targets.isGoogleBlobUrl("https://drive.google.com/abc"), false);
  assert.equal(targets.isPreviewHost("https://drive.google.com/file/d/x/view"), true);
  assert.equal(targets.isPreviewHost("https://mail.google.com/mail/u/0"), false);
  assert.equal(targets.isDocumentPath("/file/d/abc/view"), true);
  assert.equal(targets.isDocumentPath("/drive/my-drive"), false);
  assert.equal(targets.extractFileId("https://drive.google.com/file/d/abc123/view?usp=sharing"), "abc123");
  assert.equal(targets.extractFileId("https://drive.google.com/drive/folders/xyz"), null);
});

test("toolbar page total is read in several locales and shapes", () => {
  assert.equal(viewer.readPageCountFromToolbar({ querySelectorAll: () => [] }), null);
  const make = (label, value = "1") => ({
    querySelectorAll: () => [{ value, getAttribute: () => label, parentElement: null }],
  });
  assert.equal(viewer.readPageCountFromToolbar(make("Page 1 of 12")), 12);
  assert.equal(viewer.readPageCountFromToolbar(make("Halaman 1 dari 7")), 7);
  assert.equal(viewer.readPageCountFromToolbar(make("Seite 1 von 40")), 40);
  assert.equal(viewer.readPageCountFromToolbar(make("Página 1 de 3")), 3);
  assert.equal(viewer.readPageCountFromToolbar(make("Just a label")), null);
});

test("page plan merges placeholders, rasters and a larger toolbar total", () => {
  const plans = planner.buildPagePlan({
    candidates: [
      { key: "page:1", pageNumber: 1, src: "blob:1", width: 1200, height: 1600 },
      { key: "page:3", pageNumber: 3, src: "blob:3", width: 1200, height: 1600 },
    ],
    pageElements: [],
    expectedPages: 5,
  });
  assert.deepEqual(
    plans.map((plan) => plan.pageNumber),
    [1, 2, 3, 4, 5],
  );
  assert.equal(plans[1].synthetic, true);
  assert.equal(plans[0].synthetic, false);
});

test("aspect check rejects lookalike images but allows rotated pages", () => {
  assert.equal(planner.aspectMatches(1200, 1600, 600, 800), true);
  assert.equal(planner.aspectMatches(1600, 1200, 600, 800), true, "90-degree rotation must pass");
  assert.equal(planner.aspectMatches(400, 400, 600, 800), false, "a square logo is not a page");
});

test("page range parser is strict about nonsense", () => {
  assert.deepEqual(panel.parsePageRange("1-3, 5"), [1, 2, 3, 5]);
  assert.deepEqual(panel.parsePageRange(" 4 , 2 "), [2, 4]);
  assert.deepEqual(panel.parsePageRange("3-1"), [1, 2, 3], "reversed range is normalised");
  assert.equal(panel.parsePageRange(""), null);
  assert.equal(panel.parsePageRange("abc"), null);
  assert.equal(panel.parsePageRange("0"), null);
  assert.equal(panel.parsePageRange("2abc"), null, "partial numbers are not accepted");
  assert.equal(panel.parsePageRange("1,abc"), null, "one bad item invalidates the whole range");
  assert.equal(panel.parsePageRange("0,2"), null);
  assert.equal(panel.parsePageRange("1-20001"), null, "oversized ranges are rejected, not truncated");
});

test("fixture viewer is recognised as a Drive PDF viewer with 3 pages", async () => {
  const environment = await setupEngine({ html, imageMeta });
  const probe = viewer.probeViewer(environment.document);
  assert.equal(probe.info.expectedPages, 3);
  assert.equal(probe.info.kind, "drive-pdf");
  assert.ok(probe.info.scrollContainer, "scroll barrel found");
});
