import { createServer } from "node:http";
import { readFile } from "node:fs/promises";
import path from "node:path";
import { fileURLToPath } from "node:url";
import { QuestEngine } from "./src/quest-engine.mjs";

const ROOT = path.dirname(fileURLToPath(import.meta.url));
const PUBLIC = path.join(ROOT, "public");
const MAX_BODY = 1_000_000;

const TYPES = {
  ".html": "text/html; charset=utf-8",
  ".js": "text/javascript; charset=utf-8",
  ".css": "text/css; charset=utf-8",
  ".json": "application/json; charset=utf-8",
  ".svg": "image/svg+xml",
};

function json(res, status, value, extra = {}) {
  const body = JSON.stringify(value);
  res.writeHead(status, {
    "content-type": "application/json; charset=utf-8",
    "content-length": Buffer.byteLength(body),
    "cache-control": "no-store",
    "x-content-type-options": "nosniff",
    ...extra,
  });
  res.end(body);
}

function httpError(status, message) {
  return Object.assign(new Error(message), { status });
}

async function readJson(req) {
  let body = "";
  for await (const chunk of req) {
    body += chunk;
    if (Buffer.byteLength(body) > MAX_BODY) throw httpError(413, "Request body is too large.");
  }
  try {
    return JSON.parse(body);
  } catch {
    throw httpError(400, "Request body must be valid JSON.");
  }
}

async function serveStatic(req, res, pathname) {
  let relative;
  try {
    relative = decodeURIComponent(pathname);
  } catch {
    throw httpError(400, "Invalid path.");
  }
  const name = relative === "/" ? "index.html" : relative.replace(/^\/+/, "");
  const file = path.resolve(PUBLIC, name);
  if (file !== PUBLIC && !file.startsWith(`${PUBLIC}${path.sep}`)) {
    throw httpError(404, "Not found.");
  }
  let data;
  try {
    data = await readFile(file);
  } catch {
    throw httpError(404, "Not found.");
  }
  res.writeHead(200, {
    "content-type": TYPES[path.extname(file)] ?? "application/octet-stream",
    "content-length": data.length,
    "cache-control": "no-cache",
    "x-content-type-options": "nosniff",
    "referrer-policy": "no-referrer",
    "content-security-policy": "default-src 'self'; script-src 'self'; style-src 'self'; connect-src 'self'; img-src 'self' data:",
  });
  res.end(req.method === "HEAD" ? undefined : data);
}

/** Exported for hermetic API tests; the CLI starts the same handler. */
export function createQuestServer(engine = new QuestEngine()) {
  const snapshot = () => engine.snapshot();
  const exportSnapshot = () => engine.export();
  return createServer(async (req, res) => {
    try {
      const url = new URL(req.url ?? "/", "http://quest-bench.invalid");
      if (url.pathname.startsWith("/api/")) {
        if (url.pathname === "/api/health" && req.method === "GET") {
          return json(res, 200, { ok: true });
        }
        if (url.pathname === "/api/state" && req.method === "GET") {
          return json(res, 200, snapshot());
        }
        if (url.pathname === "/api/events" && req.method === "POST") {
          const result = engine.recordEvent(await readJson(req));
          return json(res, 201, { ok: true, ...result, state: snapshot() });
        }
        if (url.pathname === "/api/actions" && req.method === "POST") {
          const result = engine.record(await readJson(req));
          return json(res, 201, { ok: true, ...result, state: snapshot() });
        }
        if (url.pathname === "/api/reset" && req.method === "POST") {
          engine.reset();
          return json(res, 200, { ok: true, state: snapshot() });
        }
        if (url.pathname === "/api/export" && req.method === "GET") {
          return json(res, 200, exportSnapshot(), {
            "content-disposition": 'attachment; filename="kivotos-quest-log.json"',
          });
        }
        return json(res, 404, { error: "Unknown API route." });
      }
      if (req.method !== "GET" && req.method !== "HEAD") {
        throw httpError(405, "Method not allowed.");
      }
      return await serveStatic(req, res, url.pathname);
    } catch (error) {
      const status = error.status ?? 500;
      return json(res, status, { error: error.message ?? "Request failed." });
    }
  });
}

const isMain = process.argv[1] && path.resolve(process.argv[1]) === fileURLToPath(import.meta.url);
if (isMain) {
  const port = Number(process.env.PORT ?? 4173);
  const host = process.env.HOST ?? "0.0.0.0";
  const logPath = process.env.QUEST_LOG_PATH
    ? path.resolve(process.env.QUEST_LOG_PATH)
    : path.join(ROOT, ".state", "events.jsonl");
  const engine = new QuestEngine(undefined, { logPath });
  const server = createQuestServer(engine);
  server.listen(port, host, () => {
    console.log(`Quest bench listening on ${host}:${port} (events: memory+jsonl)`);
  });
}
