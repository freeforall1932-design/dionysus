#!/usr/bin/env node
/**
 * B2 public live-view security smoke — no Playwright or third-party deps.
 *
 * Exercises the exact upstream auth contract documented in RUNBOOK.md §8:
 * visitor = observe-only, play/manage 403, owner HMAC cookie via /owner and
 * the Gateway token, sign-out, and (with --sse) observed-only event streams.
 * Works against `npm run public` on localhost or a cloudflared tunnel URL.
 *
 *   node scripts/public_view_smoke.mjs --base http://127.0.0.1:3000 --token "$OPENCLAW_GATEWAY_TOKEN"
 *   node scripts/public_view_smoke.mjs --base https://<id>.trycloudflare.com --sse
 */

import assert from "node:assert/strict";

const args = process.argv.slice(2);
const option = (name, fallback = "") => {
  const i = args.indexOf(name);
  return i >= 0 && args[i + 1] ? args[i + 1] : fallback;
};
const BASE = option("--base", "http://127.0.0.1:3000").replace(/\/+$/, "");
const TOKEN = option("--token", process.env.OPENCLAW_GATEWAY_TOKEN || "");
const SSE = args.includes("--sse");
const JSON_OUT = args.includes("--json");

if (!TOKEN) {
  console.error("PASS: no --token / OPENCLAW_GATEWAY_TOKEN — set one (never commit it)");
  process.exit(2);
}

const results = [];
async function check(name, fn) {
  try {
    await fn();
    results.push({ name, ok: true });
    if (!JSON_OUT) console.log(`PASS  ${name}`);
  } catch (err) {
    results.push({ name, ok: false, error: String(err.message || err) });
    if (!JSON_OUT) console.log(`FAIL  ${name}: ${err.message || err}`);
  }
}
const hide = (text) => (TOKEN ? String(text).split(TOKEN).join("<redacted>") : String(text));

async function req(path, { method = "GET", cookie = "", body } = {}) {
  const headers = {};
  if (cookie) headers.cookie = cookie;
  if (body !== undefined) headers["content-type"] = "application/json";
  const r = await fetch(`${BASE}${path}`, {
    method, headers, body: body === undefined ? undefined : JSON.stringify(body),
  });
  return { status: r.status, headers: r.headers, json: async () => r.json(), text: async () => r.text() };
}

await check("visitor /kazusa/access is observe-only with signIn", async () => {
  const r = await req("/kazusa/access");
  assert.equal(r.status, 200);
  const access = await r.json();
  assert.equal(access.role, "visitor");
  assert.deepEqual(access.permissions, ["observe"]);
  assert.equal(access.signIn, true);
});

await check("visitor POST /kazusa/send (play) is 403", async () => {
  const r = await req("/kazusa/send", { method: "POST", body: { text: "smoke" } });
  assert.equal(r.status, 403);
});

await check("visitor POST /kazusa/clock (manage) is 403", async () => {
  const r = await req("/kazusa/clock", { method: "POST", body: {} });
  assert.equal(r.status, 403);
});

await check("POST /owner rejects a wrong token with 401", async () => {
  const r = await req("/owner", { method: "POST", body: { token: "wrong-token" } });
  assert.equal(r.status, 401);
});

let ownerCookie = "";
await check("POST /owner sets HMAC kazusa_owner cookie and owner role", async () => {
  const r = await req("/owner", { method: "POST", body: { token: TOKEN } });
  assert.equal(r.status, 200);
  const setCookie = r.headers.get("set-cookie") || "";
  assert.match(setCookie, /kazusa_owner=\d{1,12}\.[\w-]+/, "HMAC-signed cookie expected");
  assert.ok(!setCookie.includes(TOKEN), "cookie must never contain the raw Gateway token");
  ownerCookie = setCookie.split(";")[0];
  const access = await r.json();
  assert.equal(access.role, "owner");
  assert.deepEqual(access.permissions, ["observe", "play", "manage"]);
});

await check("owner /kazusa/access carries play + manage", async () => {
  const r = await req("/kazusa/access", { cookie: ownerCookie });
  assert.equal(r.status, 200);
  const access = await r.json();
  assert.equal(access.role, "owner");
  assert.ok(access.permissions.includes("play") && access.permissions.includes("manage"));
});

await check("DELETE /owner clears session back to visitor", async () => {
  const r = await req("/owner", { method: "DELETE", cookie: ownerCookie });
  assert.equal(r.status, 200);
  const access = await req("/kazusa/access");
  assert.equal((await access.json()).role, "visitor");
});

if (SSE) {
  await check("GET /kazusa/events filters watcher events to observed", async () => {
    const controller = new AbortController();
    const timer = setTimeout(() => controller.abort(), 4000);
    try {
      const r = await fetch(`${BASE}/kazusa/events`, { signal: controller.signal });
      assert.equal(r.status, 200);
      const reader = r.body.getReader();
      const { value } = await reader.read();
      const chunk = new TextDecoder().decode(value);
      controller.abort();
      assert.match(chunk, /^event: observed|"type":\s*"observed"/);
      assert.ok(!chunk.includes('"type":"message"'), "watchers must not get raw message events");
    } finally {
      clearTimeout(timer);
    }
  });
}

const failed = results.filter((r) => !r.ok).length;
if (JSON_OUT) console.log(JSON.stringify({ base: BASE, results, failed }, null, 2));
process.exit(failed ? 1 : 0);
