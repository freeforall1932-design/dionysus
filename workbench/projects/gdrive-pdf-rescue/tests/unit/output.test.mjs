import test from "node:test";
import assert from "node:assert/strict";
import { build } from "esbuild";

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

const output = await load("src/core/output.ts");

function installDom() {
  const clicks = [];
  const previous = {
    document: globalThis.document,
    window: globalThis.window,
    GM_download: globalThis.GM_download,
    setTimeout: globalThis.setTimeout,
  };
  globalThis.document = {
    body: { appendChild() {} },
    documentElement: { appendChild() {} },
    createElement() {
      return {
        style: {},
        click() { clicks.push({ href: this.href, filename: this.download }); },
        remove() {},
      };
    },
  };
  globalThis.window = { open() { return null; } };
  // The anchor is removed and blob URLs are revoked on timers; run those
  // cleanup callbacks immediately in this small unit test.
  globalThis.setTimeout = (callback) => { callback(); return 0; };
  return {
    clicks,
    restore() {
      for (const [key, value] of Object.entries(previous)) {
        if (value === undefined) delete globalThis[key];
        else globalThis[key] = value;
      }
    },
  };
}

const options = { filename: "document.pdf", mime: "application/pdf", preferNative: true };

test("a synchronous native error uses the anchor fallback once", async () => {
  const dom = installDom();
  try {
    globalThis.GM_download = (details) => details.onerror(new Error("native unavailable"));
    const result = await output.saveBytes(new Uint8Array([1, 2, 3]), options);
    assert.equal(result.transport, "anchor-download");
    assert.equal(dom.clicks.length, 1);
  } finally {
    dom.restore();
  }
});

test("a later native onerror still triggers the anchor fallback", async () => {
  const dom = installDom();
  try {
    let details;
    globalThis.GM_download = (value) => { details = value; };
    const result = await output.saveBytes(new Uint8Array([1, 2, 3]), options);
    assert.equal(result.transport, "native-download");
    assert.equal(dom.clicks.length, 0);
    details.onerror(new Error("transfer failed"));
    assert.equal(dom.clicks.length, 1);
    assert.equal(dom.clicks[0].filename, "document.pdf");
  } finally {
    dom.restore();
  }
});

test("native onload does not cause a duplicate anchor download", async () => {
  const dom = installDom();
  try {
    let details;
    globalThis.GM_download = (value) => { details = value; details.onload(); };
    const result = await output.saveBytes(new Uint8Array([1, 2, 3]), options);
    assert.equal(result.transport, "native-download");
    details.onerror(new Error("late error after acceptance"));
    assert.equal(dom.clicks.length, 0);
  } finally {
    dom.restore();
  }
});
