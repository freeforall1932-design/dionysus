import test from "node:test";
import assert from "node:assert/strict";
import { QuestEngine, evaluateQuest, normalizeAction } from "../src/quest-engine.mjs";
import { QUESTS, WORLD_SOURCE } from "../src/quest-data.mjs";
import { createQuestServer } from "../server.mjs";

const quest = QUESTS[0];
const makeEngine = () => new QuestEngine(QUESTS, {
  now: () => new Date("2027-01-01T12:00:00.000Z"),
});
const orderedActions = [
  { type: "talk", target: "hoshino-takanashi" },
  { type: "visit", target: "abydos_school" },
  { type: "talk", target: "nonomi-izayoi" },
  { type: "talk", target: "ayane-okusora" },
];

test("a new quest has four pending objectives and no evidence", () => {
  const state = makeEngine().snapshot();
  assert.equal(state.actionCount, 0);
  assert.equal(state.quests[0].evaluation.status, "in_progress");
  assert.equal(state.quests[0].evaluation.passedCount, 0);
  assert.deepEqual(state.quests[0].evaluation.objectives.map((objective) => objective.status), [
    "pending", "pending", "pending", "pending",
  ]);
});

test("ordered real-ID actions satisfy the complete test list", () => {
  const engine = makeEngine();
  for (const action of orderedActions) engine.record(action);
  const evaluation = engine.snapshot().quests[0].evaluation;
  assert.equal(evaluation.status, "passed");
  assert.equal(evaluation.passedCount, 4);
  assert.equal(evaluation.nextObjectiveId, null);
  assert.deepEqual(evaluation.objectives.map((objective) => objective.evidence[0].id), [
    "action-001", "action-002", "action-003", "action-004",
  ]);
});

test("a wrong target remains logged but cannot pass an objective", () => {
  const engine = makeEngine();
  engine.record({ type: "talk", target: "ayane-okusora" });
  const state = engine.snapshot();
  assert.equal(state.actionCount, 1);
  assert.equal(state.quests[0].evaluation.objectives[0].status, "pending");
  assert.equal(state.quests[0].evaluation.objectives[3].status, "pending");
});

test("NPC events are logged but never count as player evidence", () => {
  const engine = makeEngine();
  engine.record({ type: "talk", target: "hoshino-takanashi", actor: "npc", source: "kazusa-adapter" });
  const state = engine.snapshot();
  assert.equal(state.actionCount, 1);
  assert.equal(state.log[0].actor, "npc");
  assert.equal(state.quests[0].evaluation.objectives[0].status, "pending");
});

test("an early later-step action does not count until repeated in order", () => {
  const engine = makeEngine();
  engine.record({ type: "talk", target: "nonomi-izayoi" });
  engine.record(orderedActions[0]);
  engine.record(orderedActions[1]);
  let evaluation = engine.snapshot().quests[0].evaluation;
  assert.equal(evaluation.objectives[2].status, "pending");
  engine.record(orderedActions[2]);
  evaluation = engine.snapshot().quests[0].evaluation;
  assert.equal(evaluation.objectives[2].status, "passed");
  assert.equal(evaluation.objectives[2].evidence[0].id, "action-004");
});

test("aliases normalize names and action verbs without weakening target matching", () => {
  assert.deepEqual(normalizeAction({ action: "message", characterId: "Nonomi Izayoi" }), {
    type: "talk", target: "nonomi-izayoi", actor: "player", source: "api",
  });
  assert.equal(normalizeAction({ type: "move", placeId: "Abydos High School" }).target, "abydos_school");
  assert.equal(normalizeAction("talk:Hoshino").target, "hoshino-takanashi");
  assert.equal(normalizeAction({ type: "talk", target: "not-a-real-person" }).target, "not-a-real-person");
});

test("custom actions are evidence in the log but do not satisfy talk/visit objectives", () => {
  const engine = makeEngine();
  const { entry } = engine.record({ type: "custom", details: "Opened the quest tab" });
  assert.equal(entry.type, "custom");
  assert.equal(entry.target, undefined);
  assert.equal(engine.snapshot().quests[0].evaluation.passedCount, 0);
});

test("reset clears evidence and export retains source provenance", () => {
  const engine = makeEngine();
  engine.record(orderedActions[0]);
  const exported = engine.export();
  assert.equal(exported.source.commit, WORLD_SOURCE.commit);
  assert.equal(exported.log.length, 1);
  const reset = engine.reset();
  assert.equal(reset.actionCount, 0);
  assert.equal(reset.quests[0].evaluation.passedCount, 0);
});

test("invalid actions are rejected instead of being silently logged", () => {
  assert.throws(() => normalizeAction({ type: "talk" }), /target/i);
  assert.throws(() => normalizeAction({ type: "dance", target: "hoshino" }), /unsupported/i);
  assert.throws(() => normalizeAction(null), /object/i);
});

test("the HTTP API records an action and returns updated evaluation state", async (t) => {
  const server = createQuestServer(makeEngine());
  await new Promise((resolve) => server.listen(0, "127.0.0.1", resolve));
  t.after(() => new Promise((resolve) => server.close(resolve)));
  const address = server.address();
  const base = `http://127.0.0.1:${address.port}`;
  const response = await fetch(`${base}/api/actions`, {
    method: "POST",
    headers: { "content-type": "application/json" },
    body: JSON.stringify({ type: "talk", target: "Hoshino", source: "integration-test" }),
  });
  assert.equal(response.status, 201);
  const result = await response.json();
  assert.equal(result.entry.target, "hoshino-takanashi");
  assert.equal(result.state.quests[0].evaluation.objectives[0].status, "passed");
  const state = await (await fetch(`${base}/api/state`)).json();
  assert.equal(state.actionCount, 1);
});

test("evaluateQuest does not mutate the raw log", () => {
  const engine = makeEngine();
  engine.record(orderedActions[0]);
  const before = structuredClone(engine.log);
  evaluateQuest(quest, engine.log);
  assert.deepEqual(engine.log, before);
});
