#!/usr/bin/env node
/**
 * Release smoke test.
 *
 * Loads the *built* userscript from dist/ into a simulated Drive viewer, with a
 * fake userscript manager (GM_* functions) and a fake canvas, then:
 *   1. asserts the UI installed (button + panel in the DOM),
 *   2. runs the real download path from the panel's own settings,
 *   3. parses the produced PDF back with pdf.js,
 *   4. checks the 1DM transport actually goes through GM_download,
 *   5. checks the console build exposes its documented console API.
 *
 * This is the closest thing to "it works on a Drive page" that can run without a
 * browser binary, and it exercises the shipped bundle rather than the source.
 */
import assert from "node:assert/strict";
import { readFile } from "node:fs/promises";
import { setupEngine } from "./helpers/harness.mjs";
import { inspectPdf } from "./helpers/pdf-inspect.mjs";

const root = new URL("../", import.meta.url);
const read = (name) => readFile(new URL(`dist/${name}`, root), "utf8");
const html = await readFile(new URL("tests/fixtures/viewer-3page.html", root), "utf8");

const results = [];
function step(name, fn) {
  return (async () => {
    try {
      const detail = await fn();
      results.push({ ok: true, name, detail: detail ?? "" });
    } catch (error) {
      results.push({ ok: false, name, detail: error instanceof Error ? error.message : String(error) });
    }
  })();
}

/** A userscript-manager stand-in that records every privileged call. */
function installFakeManager({ handler }) {
  const calls = { downloads: [], menus: [], storage: new Map() };
  globalThis.GM_info = { scriptHandler: handler, version: "1.0.0", script: { version: "2.0.0" } };
  globalThis.GM_registerMenuCommand = (label, run) => {
    calls.menus.push({ label, run });
    return calls.menus.length;
  };
  globalThis.GM_unregisterMenuCommand = () => void 0;
  globalThis.GM_download = (details) => {
    calls.downloads.push(details);
    // 1DM semantics: a blob: URL opens the download dialog; report acceptance.
    setTimeout(() => details?.onload?.({ finalUrl: details?.url }), 0);
    return { abort() {} };
  };
  globalThis.GM_getValue = (key, fallback) => (calls.storage.has(key) ? calls.storage.get(key) : fallback);
  globalThis.GM_setValue = (key, value) => calls.storage.set(key, value);
  return calls;
}

function clearManager() {
  for (const key of ["GM_info", "GM_registerMenuCommand", "GM_unregisterMenuCommand", "GM_download", "GM_getValue", "GM_setValue"]) {
    delete globalThis[key];
  }
}

/** Build the viewer geometry the engine needs (same shape as the unit tests). */
function shapeViewer(environment) {
  const { document } = environment;
  const container = document.querySelector("[role='main']");
  container.scrollHeight = 3 * 812 + 200;
  container.clientHeight = 1000;
  container._rect = () => ({ left: 0, top: 0, width: 800, height: 1000 });
  container.scrollTo = ({ top }) => {
    container.scrollTop = Math.max(0, Math.min(container.scrollHeight - container.clientHeight, top));
  };
  container.scrollBy = ({ top }) => {
    container.scrollTop = Math.max(0, Math.min(container.scrollHeight - container.clientHeight, container.scrollTop + top));
  };
  document.querySelectorAll("[data-page-number]").forEach((page, index) => {
    page._rect = () => ({ left: 100, top: index * 812 - container.scrollTop, width: 600, height: 800 });
    page.querySelector("img")._rect = () => page.getBoundingClientRect();
    const layer = page.querySelector(".textLayer");
    layer._rect = () => page.getBoundingClientRect();
    layer.querySelectorAll("span").forEach((span, spanIndex) => {
      span._rect = () => ({ left: 120, top: index * 812 - container.scrollTop + 40 + spanIndex * 18, width: 240, height: 14 });
    });
  });
}

/** Run a built bundle in the current fake page. */
function runBundle(source, { stripMetadata = false } = {}) {
  const code = stripMetadata ? source.replace(/^\/\/ ==UserScript==[\s\S]*?\/\/ ==\/UserScript==\n/, "") : source;
  // Indirect eval keeps the bundle out of this module's scope, like a browser.
  (0, eval)(code);
}

async function prepare(handler) {
  const imageMeta = new Map();
  for (const n of [1, 2, 3]) {
    imageMeta.set(`blob:https://drive.google.com/page-${n}`, { width: 1200, height: 1600 });
  }
  const environment = await setupEngine({ html, imageMeta });
  shapeViewer(environment);
  return { environment, manager: installFakeManager({ handler }) };
}

await step("userscript: metadata, menu commands and floating UI install", async () => {
  const source = await read("gdrive-pdf-rescue.user.js");
  assert.ok(source.startsWith("// ==UserScript=="));
  assert.ok(source.includes("// @grant        GM_download"), "must grant GM_download");
  assert.ok(!/@require/.test(source), "must not depend on @require/CDN");
  const { manager } = await prepare("Tampermonkey");
  runBundle(source);
  await new Promise((resolve) => setTimeout(resolve, 30));
  assert.ok(globalThis.__gdrivePdfRescue, "console API must always be exposed");
  assert.equal(typeof globalThis.__gdrivePdfRescue.downloadPDF, "function");
  const launch = globalThis.document.getElementById("gdpr-launch");
  assert.ok(launch, "floating launch button must be in the DOM");
  assert.ok(manager.menus.length >= 3, `expected menu commands, got ${manager.menus.length}`);
  return `button + ${manager.menus.length} menu commands`;
});

await step("userscript: panel runs a rescue and produces a 3-page searchable PDF", async () => {
  const source = await read("gdrive-pdf-rescue.user.js");
  const { manager } = await prepare("Tampermonkey");
  runBundle(source);
  await new Promise((resolve) => setTimeout(resolve, 30));
  const api = globalThis.__gdrivePdfRescue;
  api.ui().open();
  const panel = globalThis.document.getElementById("gdpr-panel");
  assert.ok(panel, "panel must exist");
  assert.equal(panel.hidden, false, "panel must be open after ui().open()");

  // Drive the panel's own Start button, exactly as a user would.
  const start = [...panel.querySelectorAll("button")].find((button) => /start/i.test(button.textContent));
  assert.ok(start, "panel must have a Start button");
  start.click();
  // Wait for the run to finish: the progress strip hides on a timer we shortened.
  for (let attempt = 0; attempt < 200; attempt += 1) {
    if (globalThis.__lastSaved?.bytes?.byteLength > 1000) break;
    await new Promise((resolve) => setTimeout(resolve, 25));
  }
  const bytes = globalThis.__lastSaved?.bytes;
  assert.ok(bytes && bytes.byteLength > 1000, "a PDF must reach the download transport");
  const report = await inspectPdf(bytes);
  assert.equal(report.numPages, 3);
  assert.ok(report.pages.every((page) => page.paintsImage), "every page must paint an image");
  assert.ok(report.pages[0].text.length > 0, "text layer must be present");
  return `${report.numPages} pages, ${bytes.byteLength} bytes, transport=anchor`;
});

await step("1DM build: saves through GM_download with a blob URL", async () => {
  const source = await read("gdrive-pdf-rescue.1dm.user.js");
  assert.ok(source.includes("@compatible   1DM-Browser-Android"), "1DM build must declare compatibility");
  assert.ok(/\n\/\/ @compatible/.test(source.slice(0, 2000)), "1DM compatibility must be inside the metadata block");
  const { manager } = await prepare("1DM");
  runBundle(source);
  await new Promise((resolve) => setTimeout(resolve, 30));
  await globalThis.__gdrivePdfRescue.downloadPDF({ scrollDelay: 1, preferNativeDownload: true });
  assert.ok(manager.downloads.length >= 1, "GM_download must be called for 1DM");
  const download = manager.downloads[0];
  assert.ok(String(download.url).startsWith("blob:"), `1DM expects a blob: URL, got ${download.url}`);
  assert.ok(/\.pdf$/i.test(download.name), `filename must end in .pdf, got ${download.name}`);
  assert.equal(typeof download.onload, "function");
  return `GM_download(${download.name})`;
});

await step("console build: exposes the documented API and runs headless", async () => {
  const source = await read("gdrive-pdf-rescue.console.js");
  await prepare("Tampermonkey");
  const logs = [];
  const originalInfo = console.info;
  console.info = (...args) => logs.push(args.join(" "));
  try {
    runBundle(source);
    await new Promise((resolve) => setTimeout(resolve, 30));
  } finally {
    console.info = originalInfo;
  }
  const api = globalThis.__gdrivePdfRescue;
  assert.ok(api, "console build must expose __gdrivePdfRescue");
  for (const name of ["downloadPDF", "inspectViewer", "ui", "help", "fetchRawPdf"]) {
    assert.equal(typeof api[name], "function", `console API missing ${name}`);
  }
  assert.ok(logs.some((line) => line.includes("__gdrivePdfRescue")), "help text should be printed");
  const info = api.inspectViewer();
  assert.equal(info.expectedPages, 3);
  const result = await api.downloadPDF({ scrollDelay: 1, preferNativeDownload: false });
  assert.equal(result.pageCount, 3);
  return "headless run OK";
});

await step("bookmarklet: is a single javascript: URL that decodes to a bundle", async () => {
  const text = (await read("bookmarklet.txt")).trim();
  assert.ok(text.startsWith("javascript:"), "bookmarklet must start with javascript:");
  const decoded = decodeURIComponent(text.slice("javascript:".length));
  assert.ok(decoded.length > 100_000, "bookmarklet must carry the bundle");
  new Function(decoded); // must parse
  return `${(text.length / 1024).toFixed(0)} KB`;
});

await step("extension: manifest is valid MV3 with the preview hosts", async () => {
  const manifest = JSON.parse(await read("extension/manifest.json"));
  assert.equal(manifest.manifest_version, 3);
  assert.ok(manifest.content_scripts[0].matches.includes("https://drive.google.com/*"));
  assert.ok(manifest.host_permissions.includes("https://docs.google.com/*"));
  const content = await read("extension/content.js");
  assert.ok(content.includes("open-panel"), "content script must handle popup messages");
  assert.ok((await read("extension/popup.html")).includes("popup.js"));
  return `${manifest.content_scripts[0].matches.length} hosts`;
});

await step("extension: popup and content script agree on the message contract", async () => {
  const popup = await read("extension/popup.js");
  const content = await read("extension/content.js");
  const html = await read("extension/popup.html");

  // Every message type the popup sends must be handled by the content script,
  // and every button id the popup wires up must exist in the popup markup.
  const sent = [...popup.matchAll(/type:\s*"([^"]+)"/g)].map((match) => match[1]);
  assert.ok(sent.length >= 2, `popup should send messages, found ${sent.length}`);
  for (const type of sent) {
    assert.ok(content.includes(`"${type}"`), `content script does not handle "${type}"`);
  }
  const wired = [...popup.matchAll(/getElementById\("([^"]+)"\)/g)].map((match) => match[1]);
  assert.ok(wired.length >= 3, `popup should wire up buttons, found ${wired.length}`);
  for (const id of wired) {
    assert.ok(html.includes(`id="${id}"`), `popup.html has no element #${id}`);
  }
  return `${sent.length} message types, ${wired.length} buttons`;
});

await step("artefacts: bundles are self-contained, offline and eval-free", async () => {
  const names = [
    "gdrive-pdf-rescue.user.js",
    "gdrive-pdf-rescue.1dm.user.js",
    "gdrive-pdf-rescue.console.js",
    "extension/content.js",
  ];
  for (const name of names) {
    const source = await read(name);
    assert.ok(!/@require\b/.test(source), `${name} must not use @require`);
    assert.ok(!/\beval\s*\(/.test(source), `${name} must not use eval()`);
    assert.ok(!/new\s+Function\s*\(/.test(source), `${name} must not use new Function()`);
    const cdn = source.match(/https?:\/\/(?:cdn\.jsdelivr|unpkg\.com|cdnjs\.cloudflare\.com)/i);
    assert.ok(!cdn, `${name} references a CDN: ${cdn?.[0]}`);
    assert.ok(!/import\s*\(\s*["']https?:/.test(source), `${name} imports from a remote URL`);
  }
  return `${names.length} bundles are offline-capable`;
});

await step("artefacts: SHA256SUMS.txt matches the shipped files", async () => {
  const sums = await read("SHA256SUMS.txt");
  const lines = sums.split("\n").filter(Boolean);
  assert.ok(lines.length >= 8, `expected a checksum per artefact, found ${lines.length}`);
  const { createHash } = await import("node:crypto");
  for (const line of lines) {
    const match = line.match(/^([0-9a-f]{64})\s+(.+)$/);
    assert.ok(match, `malformed checksum line: ${line}`);
    const [, digest, path] = match;
    const data = await readFile(new URL(`dist/${path}`, root));
    const actual = createHash("sha256").update(data).digest("hex");
    assert.equal(actual, digest, `checksum mismatch for ${path}`);
  }
  return `${lines.length} checksums verified`;
});

clearManager();

const failed = results.filter((entry) => !entry.ok);
for (const entry of results) {
  console.log(`${entry.ok ? "ok  " : "FAIL"}  ${entry.name}${entry.detail ? ` — ${entry.detail}` : ""}`);
}
console.log(`\nsmoke: ${results.length - failed.length} passed, ${failed.length} failed`);
if (failed.length > 0) process.exitCode = 1;
