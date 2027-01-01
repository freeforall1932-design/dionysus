import {
  appendFileSync,
  existsSync,
  mkdirSync,
  readFileSync,
  writeFileSync,
} from "node:fs";
import path from "node:path";
import {
  ACTION_ALIASES,
  QUESTS,
  TARGET_ALIASES,
  WORLD_SOURCE,
} from "./quest-data.mjs";

const ACTION_TYPES = new Set(["talk", "visit", "custom"]);
const MAX_EVENT_TEXT = 100_000;

function text(value, fallback = "") {
  return typeof value === "string" ? value.trim() : fallback;
}

function eventText(value, field, maxLength = MAX_EVENT_TEXT) {
  if (typeof value !== "string") throw new Error(`${field} must be a string.`);
  if (value.length > maxLength) throw new Error(`${field} is too long.`);
  return value;
}

/** Normalize external adapter input without accepting unknown targets as matches. */
export function normalizeAction(input) {
  if (typeof input === "string") {
    const match = /^([^:]+):(.+)$/.exec(input.trim());
    if (!match) throw new Error("Use an action object or action:target string.");
    input = { type: match[1], target: match[2] };
  }
  if (!input || typeof input !== "object" || Array.isArray(input)) {
    throw new Error("Action must be an object.");
  }
  const rawType = text(input.type ?? input.action).toLowerCase();
  const type = ACTION_ALIASES[rawType];
  if (!type || !ACTION_TYPES.has(type)) {
    throw new Error(`Unsupported action type: ${rawType || "(empty)"}`);
  }
  const rawTarget = text(input.target ?? input.entity ?? input.characterId ?? input.placeId);
  const targetKey = rawTarget.toLowerCase();
  const target = rawTarget ? (TARGET_ALIASES[targetKey] ?? rawTarget) : null;
  if (type !== "custom" && !target) throw new Error("A target is required for talk/visit actions.");
  if (target && target.length > 200) throw new Error("Target is too long.");
  const details = text(input.details ?? input.text ?? input.message);
  if (details.length > 1000) throw new Error("Details are too long.");
  const actor = (text(input.actor) || "player").slice(0, 100);
  const source = text(input.source, "api").slice(0, 40) || "api";
  return {
    type,
    ...(target ? { target } : {}),
    ...(details ? { details } : {}),
    actor,
    source,
  };
}

/**
 * Normalize a non-action event. Generic events never enter the player-action
 * evidence list, so a conversation or runtime event cannot accidentally pass a
 * quest objective. Full message/task text is retained up to a bounded size.
 */
export function normalizeEvent(input) {
  if (!input || typeof input !== "object" || Array.isArray(input)) {
    throw new Error("Event must be an object.");
  }
  const rawType = input.type ?? input.eventType ?? input.event;
  if (typeof rawType !== "string" || !rawType.trim()) {
    throw new Error("Event type is required.");
  }
  const type = rawType.trim();
  if (type.length > 100) throw new Error("Event type is too long.");

  const source = input.source === undefined
    ? "api"
    : eventText(input.source, "source", 100).trim();
  const actor = input.actor === undefined
    ? "system"
    : eventText(input.actor, "actor", 100).trim();
  if (!source || !actor) throw new Error("Event source and actor cannot be empty.");

  const rawTarget = input.target ?? input.entity ?? input.characterId ?? input.placeId;
  const target = rawTarget === undefined
    ? undefined
    : eventText(rawTarget, "target", 200).trim();
  const rawTaskId = input.taskId ?? input.task_id;
  const taskId = rawTaskId === undefined
    ? undefined
    : eventText(rawTaskId, "taskId", 200).trim();
  const rawMessage = input.message ?? input.text ?? input.content ?? input.details;
  const message = rawMessage === undefined ? undefined : eventText(rawMessage, "message");
  const rawTask = input.task ?? input.instruction;
  const task = rawTask === undefined ? undefined : eventText(rawTask, "task");
  const payload = input.payload;
  if (payload !== undefined && (typeof payload !== "object" || payload === null)) {
    throw new Error("Event payload must be an object or array.");
  }
  if (message === undefined && task === undefined && payload === undefined) {
    throw new Error("Event needs message, task, details, or payload content.");
  }

  return {
    type,
    source,
    actor,
    ...(target ? { target } : {}),
    ...(taskId ? { taskId } : {}),
    ...(message !== undefined ? { message } : {}),
    ...(task !== undefined ? { task } : {}),
    ...(payload !== undefined ? { payload } : {}),
  };
}

/**
 * Evaluate objectives in test-list order. An action only counts after the
 * preceding objective has passed; an early action remains in the raw log but
 * cannot falsely complete a later step.
 */
export function evaluateQuest(quest, log) {
  let previousSequence = -1;
  let prerequisitePassed = true;
  const objectives = quest.objectives.map((objective) => {
    let evidence;
    if (prerequisitePassed) {
      evidence = log.find(
        (entry) =>
          entry.sequence > previousSequence &&
          entry.actor === "player" &&
          entry.type === objective.action &&
          entry.target === objective.target,
      );
      if (evidence) previousSequence = evidence.sequence;
      else prerequisitePassed = false;
    }
    return {
      ...objective,
      status: evidence ? "passed" : "pending",
      evidence: evidence ? [{ id: evidence.id, sequence: evidence.sequence }] : [],
    };
  });
  const passedCount = objectives.filter((objective) => objective.status === "passed").length;
  const next = objectives.find((objective) => objective.status !== "passed");
  return {
    status: passedCount === objectives.length ? "passed" : "in_progress",
    passedCount,
    total: objectives.length,
    nextObjectiveId: next?.id ?? null,
    objectives,
  };
}

export class QuestEngine {
  constructor(quests = QUESTS, options = {}) {
    this.quests = quests;
    this.now = options.now ?? (() => new Date());
    this.logPath = options.logPath ?? null;
    this.log = [];
    this.events = [];
    this.nextSequence = 0;
    this.load();
  }

  /** Restore the canonical event stream and the legacy action-only view. */
  load() {
    if (!this.logPath || !existsSync(this.logPath)) return;
    const lines = readFileSync(this.logPath, "utf8").split(/\r?\n/).filter((line) => line.trim());
    for (const [index, line] of lines.entries()) {
      let entry;
      try {
        entry = JSON.parse(line);
      } catch {
        throw new Error(`Invalid event log JSON at line ${index + 1}.`);
      }
      if (!entry || typeof entry !== "object" || Array.isArray(entry) ||
          !Number.isInteger(entry.sequence) || entry.sequence < 0) {
        throw new Error(`Invalid event log entry at line ${index + 1}.`);
      }
      this.events.push(entry);
      if (entry.kind === "action" || entry.kind === undefined) this.log.push(entry);
      this.nextSequence = Math.max(this.nextSequence, entry.sequence + 1);
    }
  }

  writeEntry(entry) {
    if (!this.logPath) return;
    mkdirSync(path.dirname(this.logPath), { recursive: true, mode: 0o700 });
    appendFileSync(this.logPath, `${JSON.stringify(entry)}\n`, {
      encoding: "utf8",
      mode: 0o600,
    });
  }

  appendEvent(input) {
    const sequence = this.nextSequence;
    const kind = input.kind === "action" ? "action" : "event";
    const entry = {
      ...input,
      id: `${kind === "action" ? "action" : "event"}-${String(sequence + 1).padStart(3, "0")}`,
      sequence,
      at: this.now().toISOString(),
      kind,
    };
    // Persist first so a failed write cannot create an in-memory-only entry.
    this.writeEntry(entry);
    this.events.push(entry);
    if (kind === "action") this.log.push(entry);
    this.nextSequence = sequence + 1;
    return { entry, state: this.snapshot() };
  }

  record(input) {
    const action = normalizeAction(input);
    return this.appendEvent({ ...action, kind: "action" });
  }

  recordEvent(input) {
    const event = normalizeEvent(input);
    return this.appendEvent({ ...event, kind: "event" });
  }

  reset() {
    if (this.logPath) {
      mkdirSync(path.dirname(this.logPath), { recursive: true, mode: 0o700 });
      writeFileSync(this.logPath, "", { encoding: "utf8", mode: 0o600 });
    }
    this.log = [];
    this.events = [];
    this.nextSequence = 0;
    return this.snapshot();
  }

  snapshot() {
    return {
      source: WORLD_SOURCE,
      quests: this.quests.map((quest) => ({
        ...quest,
        evaluation: evaluateQuest(quest, this.log),
      })),
      // `log` remains the action-only view used by the quest evaluator.
      log: [...this.log],
      // `events` is the complete stream, including actions and other sources.
      events: [...this.events],
      actionCount: this.log.length,
      eventCount: this.events.length,
      persistence: this.logPath ? "memory+jsonl" : "memory",
    };
  }

  export() {
    return {
      schemaVersion: 1,
      exportedAt: this.now().toISOString(),
      ...this.snapshot(),
    };
  }
}
