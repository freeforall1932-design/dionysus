/**
 * Offline hermetic test for public_view_smoke.mjs — no Kazusa server or network
 * beyond loopback. Mock implements the pinned upstream auth contract; a mutant
 * that lets visitors write must fail the smoke.
 *
 *   node --test scripts/public_view_smoke.test.mjs
 */

import assert from "node:assert/strict";
import { spawn } from "node:child_process";
import { createHash } from "node:crypto";
import { createServer } from "node:http";
import { test } from "node:test";

const SCRIPT = new URL("./public_view_smoke.mjs", import.meta.url).pathname;
const TOKEN = "test-gateway-token-0123456789abcdef";

function mockServer({ writableVisitor = false, observedSse = true } = {}) {
  const sign = (issued) => createHash("sha256").update(`kazusa-owner:${issued}:${TOKEN}`).digest("base64url");
  const cookieOf = (req) => (req.headers.cookie || "").split(";").map(s => s.trim())
    .find(s => s.startsWith("kazusa_owner="))?.slice("kazusa_owner=".length) || "";
  const isOwner = (req) => {
    const c = cookieOf(req);
    const issued = c.split(".")[0];
    return Boolean(issued && c === `${issued}.${sign(issued)}`);
  };
  const roleOf = (req) => (isOwner(req) ? "owner" : "visitor");
  const perms = (role) => (role === "owner" ? ["observe", "play", "manage"] : ["observe"]);
  return createServer((req, res) => {
    const body = (() => { const c = []; req.on("data", d => c.push(d)); return c; })();
    req.on("end", () => {
      const path = req.url.split("?")[0];
      const data = JSON.parse(Buffer.concat(body).toString() || "{}");
      if (path === "/kazusa/access") {
        res.writeHead(200, { "content-type": "application/json" });
        res.end(JSON.stringify({ role: roleOf(req), permissions: perms(roleOf(req)), signIn: true }));
      } else if (path === "/owner" && req.method === "POST") {
        if (data.token !== TOKEN) { res.writeHead(401); res.end("{}"); return; }
        const issued = String(Math.floor(Date.now() / 1000));
        res.writeHead(200, {
          "content-type": "application/json",
          "set-cookie": `kazusa_owner=${issued}.${sign(issued)}; Path=/; HttpOnly; SameSite=Strict`,
        });
        res.end(JSON.stringify({ role: "owner", permissions: perms("owner") }));
      } else if (path === "/owner" && req.method === "DELETE") {
        res.writeHead(200, { "set-cookie": "kazusa_owner=; Max-Age=0" });
        res.end("{}");
      } else if (path === "/kazusa/events") {
        res.writeHead(200, { "content-type": "text/event-stream" });
        res.end(observedSse
          ? 'event: observed\ndata: {"type":"observed","event":{"type":"typing"}}\n\n'
          : 'event: message\ndata: {"type":"message","chatId":"c1"}\n\n');
      } else if (path === "/kazusa/send" || path === "/kazusa/clock") {
        const permission = path === "/kazusa/send" ? "play" : "manage";
        const allowed = perms(roleOf(req)).includes(permission) || (writableVisitor && roleOf(req) === "visitor");
        res.writeHead(allowed ? 200 : 403, { "content-type": "application/json" });
        res.end("{}");
      } else {
        res.writeHead(404); res.end("{}");
      }
    });
  });
}

function runSmoke(base, extra = []) {
  return new Promise((resolve) => {
    const p = spawn(process.execPath, [SCRIPT, "--base", base, "--token", TOKEN, ...extra]);
    let out = "", err = "";
    p.stdout.on("data", d => out += d);
    p.stderr.on("data", d => err += d);
    p.on("close", code => resolve({ code, out, err }));
  });
}

test("passes against the visitor-only mock and never prints the token", async () => {
  const server = mockServer();
  await new Promise(r => server.listen(0, "127.0.0.1", r));
  const base = `http://127.0.0.1:${server.address().port}`;
  try {
    const r = await runSmoke(base, ["--sse", "--json"]);
    assert.equal(r.code, 0, r.out + r.err);
    assert.ok(!r.out.includes(TOKEN) && !r.err.includes(TOKEN), "token leaked");
    const parsed = JSON.parse(r.out);
    assert.equal(parsed.failed, 0);
    assert.ok(parsed.results.some(x => x.name.includes("observed")));
  } finally {
    server.close();
  }
});

test("fails when a visitor is wrongly allowed to write", async () => {
  const server = mockServer({ writableVisitor: true });
  await new Promise(r => server.listen(0, "127.0.0.1", r));
  const base = `http://127.0.0.1:${server.address().port}`;
  try {
    const r = await runSmoke(base);
    assert.equal(r.code, 1);
    assert.match(r.out, /FAIL  visitor POST \/kazusa\/send/);
  } finally {
    server.close();
  }
});

test("fails when the SSE stream leaks raw message events", async () => {
  const server = mockServer({ observedSse: false });
  await new Promise(r => server.listen(0, "127.0.0.1", r));
  const base = `http://127.0.0.1:${server.address().port}`;
  try {
    const r = await runSmoke(base, ["--sse"]);
    assert.equal(r.code, 1);
    assert.match(r.out, /FAIL  GET \/kazusa\/events/);
  } finally {
    server.close();
  }
});
