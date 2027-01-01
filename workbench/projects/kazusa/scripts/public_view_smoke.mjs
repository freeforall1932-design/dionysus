#!/usr/bin/env node
/**
 * B2 public live-view security smoke — no Playwright or third-party deps.
 *
 * Exercises the auth contract of the fork the owner actually runs
 * (`freeforall1932-design/kazusa-fork@6dfdbc2b057a`), not the older pinned
 * upstream snapshot `158ef704`. Two generations differ:
 *
 *  158ef704  public mode = everyone is `visitor`; owner pastes the Gateway
 *            token at `POST /owner` (JSON body, 200 + Access JSON).
 *  6dfdbc2   public mode = the world is PRIVATE until its owner opens it:
 *            `POST /sign-in` with `{code}` is the one door for everyone
 *            (owner = Gateway token, guests = their access code from
 *            Settings > Access). `POST /owner` is the *hosting server's*
 *            endpoint: no `Origin` header, no cookies, 204 on success.
 *            `GET /access` (owner only) reads/writes the public switch and
 *            access codes; a code is what "let others in" hands out.
 *
 * Both generations promise the same thing to a stranger: viewer = observe
 * only, `play`/`manage` routes are 403, watchers get only `observed` SSE
 * events, and no cookie ever holds the raw Gateway token.
 *
 *   node scripts/public_view_smoke.mjs --base http://127.0.0.1:3000 --token "$OPENCLAW_GATEWAY_TOKEN"
 *   node scripts/public_view_smoke.mjs --base https://<id>.trycloudflare.com --sse
 *   node scripts/public_view_smoke.mjs --base ... --token ... --json
 *   node scripts/public_view_smoke.mjs --base ... --token ... --open-world
 *
 * `--open-world` also proves the shareable-link promise end to end: the owner
 * flips `POST /access {public:true}`, and a stranger then reads `visitor` with
 * `["observe"]` only and is still 403 on `play`/`manage`. The previous value is
 * restored afterwards. Only run it against a world you own.
 *
 * Exit codes: 0 all checks pass, 1 a check failed, 2 missing --token.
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
const OPEN_WORLD = args.includes("--open-world");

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

async function req(path, { method = "GET", cookie = "", body, headers: extra = {} } = {}) {
  const headers = { ...extra };
  if (cookie) headers.cookie = cookie;
  if (body !== undefined) headers["content-type"] = "application/json";
  const r = await fetch(`${BASE}${path}`, {
    method, headers, body: body === undefined ? undefined : JSON.stringify(body),
  });
  const text = await r.text();
  let parsed;
  try { parsed = JSON.parse(text); } catch { parsed = undefined; }
  return {
    status: r.status,
    headers: r.headers,
    json: async () => parsed,
    text: async () => text,
  };
}

/** A Set-Cookie name=value pair, or "" when the response set none. */
function cookieFor(response, name) {
  const raw = response.headers.get("set-cookie") || "";
  for (const part of raw.split(/,(?=\s*[A-Za-z0-9_]+=)/)) {
    const pair = part.split(";")[0].trim();
    if (pair.startsWith(`${name}=`)) return pair;
  }
  return "";
}

const signIn = (code) => req("/sign-in", { method: "POST", body: { code } });

// --- 1. A stranger is shown nothing until let in ---------------------------
// 6dfdbc2: `GET /kazusa/access` (and every kazusa route) is 401 while the
// world is private; a world its owner opened answers `visitor` + `observe`.
await check("stranger is 401 on /kazusa/access while the world is private", async () => {
  const r = await req("/kazusa/access");
  if (r.status === 200) {
    // The owner already opened this world: it must still be observe-only.
    const access = await r.json();
    assert.equal(access.role, "visitor", "a stranger on an open world must be a visitor");
    assert.deepEqual(access.permissions, ["observe"], "a stranger must not write");
    return;
  }
  assert.equal(r.status, 401, `expected 401 (private) or 200 (visitor), got ${r.status}: ${hide(await r.text())}`);
});

await check("stranger POST /sign-in with a wrong code is 401 and sets no cookie", async () => {
  const r = await signIn("definitely-not-a-code-0123456789");
  assert.equal(r.status, 401);
  assert.equal(cookieFor(r, "kazusa_owner"), "");
  assert.equal(cookieFor(r, "kazusa_guest"), "");
});

await check("a stranger cannot read or change the access list", async () => {
  const read = await req("/access");
  assert.equal(read.status, 401, `GET /access leaked: ${hide(await read.text())}`);
  const write = await req("/access", { method: "POST", body: { public: true } });
  assert.ok([401, 403].includes(write.status), `POST /access opened the world: ${write.status}`);
});

await check("visitor POST /kazusa/send (play) is 401 or 403, never a write", async () => {
  const r = await req("/kazusa/send", { method: "POST", body: { text: "smoke" } });
  assert.ok([401, 403].includes(r.status), `send answered ${r.status}`);
});

await check("visitor POST /kazusa/clock (manage) is 401 or 403, never a write", async () => {
  const r = await req("/kazusa/clock", { method: "POST", body: {} });
  assert.ok([401, 403].includes(r.status), `clock answered ${r.status}`);
});

// --- 2. Owner signs in by access code (the fork's single door) -------------
let ownerCookie = "";
await check("POST /sign-in with the Gateway token mints an HMAC cookie", async () => {
  const r = await signIn(TOKEN);
  assert.equal(r.status, 204, `sign-in with the token answered ${r.status}`);
  const setCookie = r.headers.get("set-cookie") || "";
  assert.match(setCookie, /kazusa_owner=\d{1,12}\.[\w-]+/, "HMAC-signed cookie expected");
  assert.ok(!setCookie.includes(TOKEN), "cookie must never contain the raw Gateway token");
  assert.match(setCookie, /HttpOnly/, "cookie must be HttpOnly");
  ownerCookie = cookieFor(r, "kazusa_owner");
});

await check("owner /kazusa/access carries play + manage", async () => {
  const r = await req("/kazusa/access", { cookie: ownerCookie });
  assert.equal(r.status, 200, `owner access answered ${r.status}`);
  const access = await r.json();
  assert.equal(access.role, "owner");
  assert.ok(access.permissions.includes("play") && access.permissions.includes("manage"));
});

await check("hosting-server POST /owner (no Origin, no cookie) signs in with 204", async () => {
  // Documented host path; browsers cannot use it because they always send Origin.
  const r = await req("/owner", { method: "POST", body: { token: TOKEN } });
  assert.ok([204, 200].includes(r.status), `/owner answered ${r.status}`);
  const c = cookieFor(r, "kazusa_owner");
  assert.match(c, /kazusa_owner=\d{1,12}\.[\w-]+/);
  assert.ok(!r.headers.get("set-cookie").includes(TOKEN));
});

await check("POST /owner with a wrong token is 401", async () => {
  const r = await req("/owner", { method: "POST", body: { token: "wrong-token" } });
  assert.equal(r.status, 401);
});

await check("POST /owner from a browser (Origin set) is refused", async () => {
  const r = await req("/owner", {
    method: "POST",
    body: { token: TOKEN },
    headers: { origin: "https://evil.example" },
  });
  assert.ok([403, 404].includes(r.status), `browser /owner answered ${r.status}`);
});

await check("owner reads the world's access list (codes included, owner only)", async () => {
  const r = await req("/access", { cookie: ownerCookie });
  assert.equal(r.status, 200, `owner GET /access answered ${r.status}`);
  const access = await r.json();
  assert.equal(typeof access.public, "boolean");
  assert.ok(Array.isArray(access.members));
  // Codes are the "let others in" links: never a raw Gateway token.
  assert.ok(!JSON.stringify(access).includes(TOKEN), "access list leaked the Gateway token");
});

if (OPEN_WORLD) {
  let wasPublic;
  await check("owner opens the world: a stranger then reads visitor + observe only", async () => {
    const before = await req("/access", { cookie: ownerCookie });
    wasPublic = (await before.json()).public;
    const opened = await req("/access", { cookie: ownerCookie, method: "POST", body: { public: true } });
    assert.equal(opened.status, 200, `owner POST /access answered ${opened.status}`);
    const stranger = await req("/kazusa/access");
    assert.equal(stranger.status, 200, "an open world must answer a stranger");
    const access = await stranger.json();
    assert.equal(access.role, "visitor");
    assert.deepEqual(access.permissions, ["observe"], "an open world must never grant play");
    const send = await req("/kazusa/send", { method: "POST", body: { text: "smoke" } });
    assert.equal(send.status, 403, `visitor send on an open world answered ${send.status}`);
  });
  await check("owner restores the access switch", async () => {
    if (wasPublic === undefined) return;
    const r = await req("/access", { cookie: ownerCookie, method: "POST", body: { public: wasPublic } });
    assert.equal(r.status, 200);
  });
}

await check("DELETE /sign-in clears the owner session", async () => {
  const r = await req("/sign-in", { method: "DELETE", cookie: ownerCookie });
  assert.equal(r.status, 204, `sign-out answered ${r.status}`);
  const after = await req("/kazusa/access");
  // Back to a stranger: 401 while private, visitor if the world is open.
  if (after.status === 200) {
    const access = await after.json();
    assert.equal(access.role, "visitor", "signed-out browser is still the owner");
    assert.deepEqual(access.permissions, ["observe"]);
  } else {
    assert.equal(after.status, 401);
  }
});

if (SSE) {
  await check("GET /kazusa/events filters watcher events to observed", async () => {
    const controller = new AbortController();
    const timer = setTimeout(() => controller.abort(), 4000);
    try {
      const r = await fetch(`${BASE}/kazusa/events`, { signal: controller.signal });
      // A private world refuses the stream outright; an open one must filter.
      if (r.status === 401) return;
      assert.equal(r.status, 200, `events answered ${r.status}`);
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
if (JSON_OUT) {
  console.log(JSON.stringify({
    base: BASE,
    contract: "kazusa-fork@6dfdbc2",
    results,
    failed,
  }, null, 2));
}
process.exit(failed ? 1 : 0);
