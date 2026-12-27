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

const network = await load("src/core/network.ts");
const preflight = await load("src/core/preflight.ts");

function streamResponse(chunks, { ok = true, status = 200, headers = {}, close = true } = {}) {
  let cancelled = false;
  const body = new ReadableStream({
    start(controller) {
      for (const chunk of chunks) controller.enqueue(chunk);
      if (close) controller.close();
    },
    cancel() {
      cancelled = true;
    },
  });
  return {
    response: {
      ok,
      status,
      headers: { get: (name) => headers[name.toLowerCase()] ?? null },
      body,
    },
    wasCancelled: () => cancelled,
  };
}

test("PDF header probing reads only five bytes and cancels an ignored Range response", async () => {
  const { response, wasCancelled } = streamResponse([new TextEncoder().encode("%PDF-1.7\nmore bytes")], { close: false });
  const prefix = await network.readResponsePrefix(response, 5);
  assert.deepEqual([...prefix], [...new TextEncoder().encode("%PDF-")]);
  assert.equal(wasCancelled(), true);
});

test("complete response reads reject an oversized body and cancel it", async () => {
  const { response, wasCancelled } = streamResponse([new Uint8Array(9)], { close: false });
  await assert.rejects(() => network.readResponseBytes(response, 8), network.ResponseTooLargeError);
  assert.equal(wasCancelled(), true);
});

test("declared oversized responses are rejected before reading", async () => {
  const { response, wasCancelled } = streamResponse([new Uint8Array(2)], {
    headers: { "content-length": "100" },
  });
  await assert.rejects(() => network.readResponseBytes(response, 8), network.ResponseTooLargeError);
  assert.equal(wasCancelled(), true);
});

test("direct PDF fetch enforces its byte cap and validates the complete header", async () => {
  const originalFetch = globalThis.fetch;
  try {
    globalThis.fetch = async () => streamResponse([new TextEncoder().encode("%PDF-1.7\nbody")]).response;
    const bytes = await preflight.fetchRawPdf("https://example.test/document", undefined, 1024);
    assert.ok(bytes);
    assert.equal(new TextDecoder().decode(bytes.slice(0, 5)), "%PDF-");

    globalThis.fetch = async () => streamResponse([new Uint8Array(32)]).response;
    assert.equal(await preflight.fetchRawPdf("https://example.test/large", undefined, 8), null);

    globalThis.fetch = async () => streamResponse([new TextEncoder().encode("not a pdf")]).response;
    assert.equal(await preflight.fetchRawPdf("https://example.test/not-pdf"), null);
  } finally {
    globalThis.fetch = originalFetch;
  }
});
