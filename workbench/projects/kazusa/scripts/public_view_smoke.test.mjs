/**
 * Offline hermetic test for public_view_smoke.mjs — no Kazusa server or network
 * beyond loopback.
 *
 * The mock mirrors `freeforall1932-design/kazusa-fork@6dfdbc2b057a`: a private
 * world by default, one sign-in door (`POST /sign-in` with `{code}`, 204), host
 * sign-in at `POST /owner` (204, no Origin), `GET/POST /access` owner-only, and
 * watchers seeing only `observed` SSE. Mutants that open the world to a
 * stranger must fail the smoke.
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

function mockServer({ writableVisitor = false, observedSse = true, publicWorld = false } = {}) {
  let isPublic = publicWorld;
  // Same shape as owner-session.ts: HMAC over `kazusa-owner:<issued>`.
  const sign = (issued) =>
    createHash("sha256").update(`kazusa-owner:${issued}:${TOKEN}`).digest("base64url");
  const cookieOf = (req) =>
    (req.headers.cookie || "")
      .split(";")
      .map((s) => s.trim())
      .find((s) => s.startsWith("kazusa_owner="))
      ?.slice("kazusa_owner=".length) || "";
  const isOwner = (req) => {
    const c = cookieOf(req);
    const issued = c.split(".")[0];
    return Boolean(issued && c === `${issued}.${sign(issued)}`);
  };
  const ownerCookieHeader = () => {
    const issued = String(Math.floor(Date.now() / 1000));
    return `kazusa_owner=${issued}.${sign(issued)}; Path=/; HttpOnly; SameSite=Lax`;
  };
  const roleOf = (req) => (isOwner(req) ? "owner" : "visitor");
  const perms = (role) => (role === "owner" ? ["observe", "play", "manage"] : ["observe"]);
  // Private world: only an owner cookie reaches anything. Open world: visitor.
  const isPrivate = () => !isPublic;
  const accessJson = (req) => ({
    role: roleOf(req),
    permissions: perms(roleOf(req)),
    signIn: true,
  });

  return createServer((req, res) => {
    const chunks = [];
    req.on("data", (d) => chunks.push(d));
    req.on("end", () => {
      const path = req.url.split("?")[0];
      const raw = Buffer.concat(chunks).toString();
      const data = raw ? JSON.parse(raw) : {};
      const json = (status, body, headers = {}) => {
        res.writeHead(status, { "content-type": "application/json", ...headers });
        res.end(body === undefined ? "" : JSON.stringify(body));
      };
      const isBrowser = Boolean(req.headers.origin);

      // --- sign-in: the fork's one door for owner and guests -------------
      if (path === "/sign-in" && req.method === "POST") {
        if (data.code === TOKEN) {
          res.writeHead(204, { "set-cookie": ownerCookieHeader() });
          res.end();
          return;
        }
        json(401, { error: "That access code doesn't work." });
        return;
      }
      if (path === "/sign-in" && req.method === "DELETE") {
        res.writeHead(204, { "set-cookie": "kazusa_owner=; Path=/; Max-Age=0" });
        res.end();
        return;
      }

      // --- host sign-in: no Origin allowed, 204 ---------------------------
      if (path === "/owner" && req.method === "POST") {
        if (isBrowser) {
          json(403, { error: "Use the same origin for this request." });
          return;
        }
        if (data.token !== TOKEN) {
          json(401, { error: "That isn't this server's token." });
          return;
        }
        res.writeHead(204, { "set-cookie": ownerCookieHeader() });
        res.end();
        return;
      }

      // --- access list: owner only ----------------------------------------
      if (path === "/access") {
        if (!isOwner(req)) {
          json(401, { error: "This world is private." });
          return;
        }
        if (req.method === "GET") {
          json(200, { public: isPublic, members: [] });
          return;
        }
        if (req.method === "POST") {
          if (typeof data.public === "boolean") isPublic = data.public;
          json(200, { public: isPublic, members: [] });
          return;
        }
      }

      // --- /kazusa/access --------------------------------------------------
      if (path === "/kazusa/access") {
        if (isPrivate() && !isOwner(req)) {
          json(401, { error: "This world is private." });
          return;
        }
        json(200, accessJson(req));
        return;
      }

      // --- write routes ----------------------------------------------------
      if (path === "/kazusa/send" || path === "/kazusa/clock") {
        const permission = path === "/kazusa/send" ? "play" : "manage";
        if (isPrivate() && !isOwner(req)) {
          json(401, { error: "This world is private." });
          return;
        }
        const allowed =
          perms(roleOf(req)).includes(permission) ||
          (writableVisitor && roleOf(req) === "visitor");
        json(allowed ? 200 : 403, {});
        return;
      }

      // --- SSE --------------------------------------------------------------
      if (path === "/kazusa/events") {
        if (isPrivate() && !isOwner(req)) {
          json(401, { error: "This world is private." });
          return;
        }
        res.writeHead(200, { "content-type": "text/event-stream" });
        res.end(
          observedSse
            ? 'event: observed\ndata: {"type":"observed","event":{"type":"typing"}}\n\n'
            : 'event: message\ndata: {"type":"message","chatId":"c1"}\n\n',
        );
        return;
      }

      json(404, {});
    });
  });
}

function runSmoke(base, extra = []) {
  return new Promise((resolve) => {
    const p = spawn(process.execPath, [SCRIPT, "--base", base, "--token", TOKEN, ...extra]);
    let out = "";
    let err = "";
    p.stdout.on("data", (d) => (out += d));
    p.stderr.on("data", (d) => (err += d));
    p.on("close", (code) => resolve({ code, out, err }));
  });
}

async function withServer(options, fn) {
  const server = mockServer(options);
  await new Promise((r) => server.listen(0, "127.0.0.1", r));
  const base = `http://127.0.0.1:${server.address().port}`;
  try {
    return await fn(base);
  } finally {
    server.close();
  }
}

test("passes against the private-world mock and never prints the token", async () => {
  await withServer({}, async (base) => {
    const r = await runSmoke(base, ["--sse", "--json"]);
    assert.equal(r.code, 0, r.out + r.err);
    assert.ok(!r.out.includes(TOKEN) && !r.err.includes(TOKEN), "token leaked");
    const parsed = JSON.parse(r.out);
    assert.equal(parsed.failed, 0);
    assert.equal(parsed.contract, "kazusa-fork@6dfdbc2");
    assert.ok(parsed.results.some((x) => x.name.includes("private")));
  });
});

test("passes against an already-open world (still observe-only)", async () => {
  await withServer({ publicWorld: true }, async (base) => {
    const r = await runSmoke(base, ["--sse", "--json"]);
    assert.equal(r.code, 0, r.out + r.err);
    const parsed = JSON.parse(r.out);
    assert.equal(parsed.failed, 0);
  });
});

test("fails when a stranger can write to the world", async () => {
  await withServer({ writableVisitor: true, publicWorld: true }, async (base) => {
    const r = await runSmoke(base, ["--json"]);
    assert.equal(r.code, 1, r.out + r.err);
    const failedNames = JSON.parse(r.out).results.filter((x) => !x.ok).map((x) => x.name);
    assert.ok(
      failedNames.some((n) => n.includes("/kazusa/send")),
      `expected the send check to fail, got: ${failedNames.join(", ")}`,
    );
  });
});

test("fails when the SSE stream leaks raw message events", async () => {
  await withServer({ observedSse: false, publicWorld: true }, async (base) => {
    const r = await runSmoke(base, ["--sse", "--json"]);
    assert.equal(r.code, 1, r.out + r.err);
    const failedNames = JSON.parse(r.out).results.filter((x) => !x.ok).map((x) => x.name);
    assert.ok(
      failedNames.some((n) => n.includes("/kazusa/events")),
      `expected the events check to fail, got: ${failedNames.join(", ")}`,
    );
  });
});

test("a wrong sign-in code never sets a cookie", async () => {
  // Guard on the smoke's own contract: the mock must refuse unknown codes, so
  // the "wrong code" check is meaningful rather than vacuously green.
  await withServer({ publicWorld: true }, async (base) => {
    const r = await fetch(`${base}/sign-in`, {
      method: "POST",
      headers: { "content-type": "application/json" },
      body: JSON.stringify({ code: "nope" }),
    });
    assert.equal(r.status, 401);
    assert.equal(r.headers.get("set-cookie"), null);
  });
});

test("--open-world proves the shareable link is observe-only", async () => {
  await withServer({}, async (base) => {
    const r = await runSmoke(base, ["--open-world", "--json"]);
    assert.equal(r.code, 0, r.out + r.err);
    const parsed = JSON.parse(r.out);
    assert.equal(parsed.failed, 0);
    assert.ok(parsed.results.some((x) => x.name.includes("owner opens the world")));
  });
});
