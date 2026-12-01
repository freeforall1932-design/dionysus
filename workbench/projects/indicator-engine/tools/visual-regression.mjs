// visual-regression.mjs — golden-image test for the rendered UI.
//
// This is the companion to render-screenshot.mjs, not a replacement:
//   * render-screenshot.mjs renders and answers "did anything get painted?"
//     (--check, structural assertions);
//   * this file renders the same way and answers "is it the same picture as
//     last time?" — a pixel-level regression gate.
//
// No browser is available here, but a DOM plus a real rasteriser is enough:
// jsdom for the DOM, @napi-rs/canvas (Skia) for the pixels, resvg for the SVG
// drawing layer. See docs/screenshots-2026-11-30.md for the honest limits.
//
//   node tools/visual-regression.mjs            # compare against golden/
//   node tools/visual-regression.mjs --update   # rewrite golden/ (review the diff!)
//
// A golden image is only useful if it is stable: the scene list is fixed, the
// data generator is seeded, and the viewport is declared rather than measured.

import { execFileSync } from "node:child_process";
import { readFileSync, writeFileSync, mkdirSync, existsSync } from "node:fs";
import { join, dirname } from "node:path";
import { fileURLToPath } from "node:url";
import { createCanvas, loadImage } from "@napi-rs/canvas";

const here = dirname(fileURLToPath(import.meta.url));
const root = join(here, "..");
const GOLDEN = join(root, "docs/screenshots/golden");
const ACTUAL = join(root, "docs/screenshots/actual");
const update = process.argv.includes("--update");

/** The scenes, expressed in render-screenshot.mjs's own flags. Keep it short:
 *  each one costs a couple of seconds. */
const SCENES = [
  { name: "candles-ema-rsi", args: ["--type", "candles"] },
  { name: "line", args: ["--type", "line"] },
  { name: "bars", args: ["--type", "bars"] },
  { name: "hollow", args: ["--type", "hollow"] },
  { name: "drawings-fib-trend-measure", args: ["--type", "candles", "--draw", "fib,trend,measure"] },
];

// Antialiasing can shift a pixel by a step or two between machines; a layout or
// colour change moves thousands. So judge on the share of pixels that moved a
// noticeable amount, not on byte equality.
const PIXEL_DELTA = 12;        // per-channel difference that counts as "changed"
const MAX_CHANGED_SHARE = 0.002;  // 0.2% of pixels

const fails = [];
const ok = (name, cond, extra = "") => {
  if (cond) console.log(`  ok   ${name}${extra ? " — " + extra : ""}`);
  else { console.log(`  FAIL ${name}${extra ? " — " + extra : ""}`); fails.push(name); }
};

async function compare(goldenPath, actualPath) {
  const [ga, aa] = await Promise.all([loadImage(goldenPath), loadImage(actualPath)]);
  const w = Math.min(ga.width, aa.width), h = Math.min(ga.height, aa.height);
  const cv = createCanvas(w, h);
  const ctx = cv.getContext("2d");
  ctx.drawImage(ga, 0, 0);
  const a = ctx.getImageData(0, 0, w, h).data;
  ctx.clearRect(0, 0, w, h);
  ctx.drawImage(aa, 0, 0);
  const b = ctx.getImageData(0, 0, w, h).data;

  let changed = 0;
  const total = w * h;
  for (let i = 0; i < total * 4; i += 4) {
    if (Math.abs(a[i] - b[i]) > PIXEL_DELTA || Math.abs(a[i + 1] - b[i + 1]) > PIXEL_DELTA || Math.abs(a[i + 2] - b[i + 2]) > PIXEL_DELTA) {
      changed += 1;
    }
  }
  return { changed, total, share: changed / total, sizeMismatch: ga.width !== aa.width || ga.height !== aa.height };
}

mkdirSync(GOLDEN, { recursive: true });
mkdirSync(ACTUAL, { recursive: true });

for (const scene of SCENES) {
  const actual = join(ACTUAL, `${scene.name}.png`);
  execFileSync(process.execPath, [join(root, "tools/render-screenshot.mjs"), "--out", actual, ...scene.args], {
    cwd: root, stdio: ["ignore", "ignore", "inherit"],
  });
  const golden = join(GOLDEN, `${scene.name}.png`);

  if (update || !existsSync(golden)) {
    writeFileSync(golden, readFileSync(actual));
    ok(`${scene.name} — golden written`, true, update ? "updated" : "first run");
    continue;
  }

  const d = await compare(golden, actual);
  ok(`${scene.name} — matches golden`,
    !d.sizeMismatch && d.share <= MAX_CHANGED_SHARE,
    `changed ${d.changed}/${d.total} px (${(d.share * 100).toFixed(3)}%), budget ${(MAX_CHANGED_SHARE * 100).toFixed(1)}%`);
}

console.log(fails.length
  ? `VISUAL FAIL (${fails.length}): ${fails.join(", ")}\n  actual images left in docs/screenshots/actual/ for inspection`
  : "VISUAL PASS");
process.exit(fails.length ? 1 : 0);
