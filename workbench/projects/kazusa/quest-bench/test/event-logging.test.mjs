import test from "node:test";
import assert from "node:assert/strict";
import { mkdtempSync, readFileSync, rmSync } from "node:fs";
import { tmpdir } from "node:os";
import path from "node:path";
import { QuestEngine } from "../src/quest-engine.mjs";
import { QUESTS } from "../src/quest-data.mjs";
import { createQuestServer } from "../server.mjs";
import {
  extractHandoffTasks,
  extractWorklistTasks,
  sessionEvents,
} from "../scripts/import-session.mjs";

const now = () => new Date("2027-01-01T12:00:00.000Z");
const tempDir = (t) => {
  const directory = mkdtempSync(path.join(tmpdir(), "kazusa-event-log-"));
  t.after(() => rmSync(directory, { recursive: true, force: true }));
  return directory;
};

test("generic events retain full text without becoming quest action evidence", () => {
  const engine = new QuestEngine(QUESTS, { now });
  const fullMessage = `Question ${"x".repeat(5000)}`;
  const result = engine.recordEvent({
    source: "conversation",
    actor: "user",
    type: "message",
    message: fullMessage,
  });
  assert.equal(result.entry.message, fullMessage);
  assert.equal(result.entry.kind, "event");
  assert.equal(engine.snapshot().actionCount, 0);
  assert.equal(engine.snapshot().log.length, 0);
  assert.equal(engine.snapshot().events.length, 1);
  assert.equal(engine.snapshot().quests[0].evaluation.passedCount, 0);
});

test("JSONL persistence restores events and actions, and reset clears both", (t) => {
  const file = path.join(tempDir(t), "events.jsonl");
  const engine = new QuestEngine(QUESTS, { now, logPath: file });
  engine.recordEvent({ source: "conversation", actor: "assistant", type: "message", message: "Full response" });
  engine.record({ type: "talk", target: "hoshino-takanashi" });
  const restored = new QuestEngine(QUESTS, { now, logPath: file });
  assert.equal(restored.snapshot().eventCount, 2);
  assert.equal(restored.snapshot().actionCount, 1);
  assert.equal(restored.snapshot().events[0].message, "Full response");
  assert.equal(restored.snapshot().quests[0].evaluation.objectives[0].status, "passed");
  restored.reset();
  assert.equal(readFileSync(file, "utf8"), "");
  assert.equal(restored.snapshot().eventCount, 0);
  assert.equal(restored.snapshot().actionCount, 0);
});

test("HTTP event ingestion and export include full events while actions remain separate", async (t) => {
  const file = path.join(tempDir(t), "events.jsonl");
  const engine = new QuestEngine(QUESTS, { now, logPath: file });
  const server = createQuestServer(engine);
  await new Promise((resolve) => server.listen(0, "127.0.0.1", resolve));
  t.after(() => new Promise((resolve) => server.close(resolve)));
  const base = `http://127.0.0.1:${server.address().port}`;
  const fullText = "Earlier question with full text\nsecond line";
  const eventResponse = await fetch(`${base}/api/events`, {
    method: "POST",
    headers: { "content-type": "application/json" },
    body: JSON.stringify({ source: "conversation", actor: "user", type: "message", message: fullText }),
  });
  assert.equal(eventResponse.status, 201);
  const eventResult = await eventResponse.json();
  assert.equal(eventResult.entry.message, fullText);
  assert.equal(eventResult.state.eventCount, 1);
  assert.equal(eventResult.state.actionCount, 0);
  const actionResponse = await fetch(`${base}/api/actions`, {
    method: "POST",
    headers: { "content-type": "application/json" },
    body: JSON.stringify({ type: "talk", target: "hoshino-takanashi" }),
  });
  assert.equal(actionResponse.status, 201);
  const actionResult = await actionResponse.json();
  assert.equal(actionResult.state.eventCount, 2);
  assert.equal(actionResult.state.actionCount, 1);
  assert.equal(actionResult.state.quests[0].evaluation.passedCount, 1);
  const exported = await (await fetch(`${base}/api/export`)).json();
  assert.equal(exported.events.length, 2);
  assert.equal(exported.log.length, 1);
  assert.equal(exported.events[0].message, fullText);
});

test("session import extracts complete unchecked task text and stable event IDs", () => {
  const worklist = [
    "- [x] Finished item",
    "- [ ] **Open item** first line",
    "  continuation line",
    "",
    "- [ ] Another open item",
  ].join("\n");
  const handoff = [
    "## Immediate next steps (pick from WORKLIST.md)",
    "- Highest-value next: first handoff task",
    "  with continuation",
    "- Then wire the next task.",
    "",
    "## File map",
    "- Not a next step",
  ].join("\n");
  assert.equal(extractWorklistTasks(worklist).length, 2);
  assert.equal(extractWorklistTasks(worklist)[0].message, "- [ ] **Open item** first line\n  continuation line");
  assert.equal(extractHandoffTasks(handoff).length, 2);
  assert.match(extractHandoffTasks(handoff)[0].message, /with continuation/);
  const events = sessionEvents(handoff, worklist);
  assert.equal(events.length, 4);
  assert.ok(events.every((event) => event.type === "task" && event.message && event.taskId));
  assert.deepEqual(sessionEvents(handoff, worklist).map((event) => event.taskId), events.map((event) => event.taskId));
});
