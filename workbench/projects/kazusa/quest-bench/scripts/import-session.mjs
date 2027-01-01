import { createHash } from "node:crypto";
import { readFileSync } from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";

const SCRIPT_DIR = path.dirname(fileURLToPath(import.meta.url));
const KAZUSA_ROOT = path.resolve(SCRIPT_DIR, "..", "..");

function markdownItems(lines, { start = 0, end = lines.length, unchecked = false } = {}) {
  const items = [];
  for (let index = start; index < end; index += 1) {
    const isItem = unchecked ? /^- \[ \]\s+/.test(lines[index]) : /^-\s+/.test(lines[index]);
    if (!isItem) continue;
    const parts = [lines[index]];
    let next = index + 1;
    while (next < end && lines[next].trim() && !/^-\s+/.test(lines[next]) && !/^#{1,6}\s+/.test(lines[next])) {
      parts.push(lines[next]);
      next += 1;
    }
    items.push({ message: parts.join("\n"), line: index + 1 });
    index = next - 1;
  }
  return items;
}

export function extractWorklistTasks(markdown) {
  return markdownItems(markdown.split(/\r?\n/), { unchecked: true });
}

export function extractHandoffTasks(markdown) {
  const lines = markdown.split(/\r?\n/);
  const start = lines.findIndex((line) => line.startsWith("## Immediate next steps"));
  if (start < 0) return [];
  const nextHeading = lines.findIndex((line, index) => index > start && line.startsWith("## "));
  return markdownItems(lines, { start: start + 1, end: nextHeading < 0 ? lines.length : nextHeading });
}

function taskId(source, message) {
  const digest = createHash("sha256").update(`${source}\0${message}`).digest("hex").slice(0, 16);
  return `${source}-${digest}`;
}

function asEvent(item, source, sourceFile, status) {
  return {
    source,
    actor: "system",
    type: "task",
    taskId: taskId(source, item.message),
    message: item.message,
    payload: { sourceFile, line: item.line, status },
  };
}

export function sessionEvents(handoffMarkdown, worklistMarkdown) {
  return [
    ...extractHandoffTasks(handoffMarkdown).map((item) =>
      asEvent(item, "session-handoff", "SESSION_HANDOFF.md", "immediate-next-step")),
    ...extractWorklistTasks(worklistMarkdown).map((item) =>
      asEvent(item, "worklist", "WORKLIST.md", "unchecked")),
  ];
}

async function main() {
  const handoff = readFileSync(path.join(KAZUSA_ROOT, "SESSION_HANDOFF.md"), "utf8");
  const worklist = readFileSync(path.join(KAZUSA_ROOT, "WORKLIST.md"), "utf8");
  const events = sessionEvents(handoff, worklist);
  const base = (process.env.QUEST_BENCH_URL ?? "http://127.0.0.1:4173").replace(/\/+$/, "");
  const stateResponse = await fetch(`${base}/api/state`);
  if (!stateResponse.ok) throw new Error(`Could not read quest-bench state: HTTP ${stateResponse.status}`);
  const state = await stateResponse.json();
  const existing = new Set((state.events ?? []).map((entry) => entry.taskId).filter(Boolean));
  let imported = 0;
  let skipped = 0;
  for (const event of events) {
    if (existing.has(event.taskId)) {
      skipped += 1;
      continue;
    }
    const response = await fetch(`${base}/api/events`, {
      method: "POST",
      headers: { "content-type": "application/json" },
      body: JSON.stringify(event),
    });
    if (!response.ok) throw new Error(`Could not import ${event.taskId}: HTTP ${response.status} ${await response.text()}`);
    existing.add(event.taskId);
    imported += 1;
  }
  console.log(`Imported ${imported} historical task events; skipped ${skipped} already logged.`);
}

if (process.argv[1] && path.resolve(process.argv[1]) === fileURLToPath(import.meta.url)) {
  main().catch((error) => {
    console.error(error.message);
    process.exitCode = 1;
  });
}
