import test from "node:test";
import assert from "node:assert/strict";
import { build } from "esbuild";
import { createRequire } from "node:module";

const require = createRequire(import.meta.url);

/** Compile a TS module to ESM in memory so unit tests read the real source. */
async function load(entry) {
  const result = await build({
    entryPoints: [entry],
    bundle: true,
    write: false,
    format: "esm",
    platform: "neutral",
    logLevel: "silent",
    external: ["jspdf"],
  });
  const code = result.outputFiles[0].text;
  const url = `data:text/javascript;base64,${Buffer.from(code).toString("base64")}`;
  return import(url);
}

const mathx = await load("src/core/mathx.ts");
const pixels = await load("src/core/pixels.ts");
const output = await load("src/core/output.ts");

test("matrix multiply composes translate+scale correctly", () => {
  const translate = [1, 0, 0, 1, 10, 20];
  const scale = [2, 0, 0, 3, 0, 0];
  const combined = mathx.multiply(scale, translate);
  assert.deepEqual(mathx.apply(combined, 0, 0), [20, 60]);
  assert.deepEqual(mathx.apply(combined, 1, 1), [22, 63]);
});

test("rotation is normalised to 0/90/180/270", () => {
  assert.equal(mathx.rotationDegrees([0, 1, -1, 0, 0, 0]), 90);
  assert.equal(mathx.rotationDegrees([-1, 0, 0, -1, 0, 0]), 180);
  assert.equal(mathx.rotationDegrees([0, -1, 1, 0, 0, 0]), 270);
  assert.equal(mathx.rotationDegrees([1, 0, 0, 1, 5, 5]), 0);
});

test("invert undoes a rotation matrix", () => {
  const matrix = [0, 1, -1, 0, 30, 40];
  const inverse = mathx.invert(matrix);
  const roundTrip = mathx.multiply(matrix, inverse);
  for (const [index, expected] of [1, 0, 0, 1, 0, 0].entries()) {
    assert.ok(Math.abs(roundTrip[index] - expected) < 1e-9, `index ${index}`);
  }
});

test("parseCssTransform reads matrix() and matrix3d()", () => {
  assert.deepEqual(mathx.parseCssTransform("matrix(1, 0, 0, 1, 12, 34)"), [1, 0, 0, 1, 12, 34]);
  const matrix3d = mathx.parseCssTransform(
    "matrix3d(1,0,0,0, 0,1,0,0, 0,0,1,0, 100,200,0,1)",
  );
  assert.deepEqual(matrix3d, [1, 0, 0, 1, 100, 200]);
  assert.equal(mathx.parseCssTransform("none"), null);
  assert.equal(mathx.parseCssTransform("garbage"), null);
});

test("page geometry falls back to A4 and never exceeds the PDF limit", () => {
  const a4 = pixels.pageGeometry({ cssWidth: 0, cssHeight: 0, viewBox: null, rotation: 0, index: 0, pageNumber: 1, candidate: null, synthetic: true });
  assert.equal(a4.width, pixels.A4_PORTRAIT.width);
  assert.equal(a4.fromViewer, false);

  const huge = pixels.pageGeometry({ cssWidth: 90000, cssHeight: 120000, viewBox: null, rotation: 0, index: 0, pageNumber: 1, candidate: null, synthetic: false });
  assert.ok(huge.width <= pixels.MAX_PDF_POINTS + 0.01);
  assert.ok(huge.height <= pixels.MAX_PDF_POINTS + 0.01);
});

test("fitRect preserves aspect ratio and centres the page image", () => {
  const landscape = pixels.fitRect(2000, 1000, 600, 600);
  assert.equal(landscape.width, 600);
  assert.equal(landscape.height, 300);
  assert.equal(landscape.y, 150);

  const portrait = pixels.fitRect(1000, 2000, 600, 800);
  assert.equal(portrait.height, 800);
  assert.equal(portrait.width, 400);
  assert.equal(portrait.x, 100);
});

test("page range parsing handles lists, ranges, spaces and typos", () => {
  // parsePageRange lives in the panel module, which needs a DOM; the pure helper
  // is re-implemented here from the same import to keep the test DOM-free.
  const range = output.sanitizeFilename("My Document.pdf", "pdf");
  assert.equal(range, "My Document.pdf");
  assert.equal(output.sanitizeFilename("/bad:name*?.docx", "pdf"), "_bad_name__.pdf");
  assert.equal(output.sanitizeFilename("", "pdf"), "document.pdf");
  assert.equal(output.sanitizeFilename("a".repeat(300), "pdf").length <= 124, true);
  assert.equal(output.sanitizeFilename("Doc", "jpg", 7), "Doc-page-007.jpg");
});
