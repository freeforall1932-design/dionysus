/**
 * Offline tests for the frame → scene-event bridge. Run with:
 *
 *   node --experimental-strip-types scene-bridge.test.ts
 *
 * The bridge is the proof that the overlay reuses the existing scene store:
 * it emits the same `SceneEvent`s a live director would, so `SceneFigure`,
 * `DialogueBox`, and `Backdrop` render the story through the real renderer.
 */

import { frameToEvents } from "./scene-bridge.ts";
import { reactionFrame } from "./emoji-board.ts";
import { MOCK_CAST, MOCK_CHAT, GHOST_VIEWER } from "./mock-cast.ts";

let passed = 0;
let failed = 0;

function assert(cond: boolean, msg: string): void {
  if (cond) {
    passed += 1;
  } else {
    failed += 1;
    console.error(`FAIL: ${msg}`);
  }
}

function eq<T>(actual: T, expected: T, msg: string): void {
  assert(
    actual === expected,
    `${msg} (got ${String(actual)}, want ${String(expected)})`,
  );
}

const beatLine = MOCK_CHAT[3]; // kyouyama with 💧
const frame = reactionFrame(MOCK_CAST, beatLine);
eq(frame.isStory, true, "beat line is a story beat");
const events = frameToEvents(frame, 1000, GHOST_VIEWER.id);

eq(events.length, 3, "a frame emits three events (members, look, message)");
eq(events[0].type, "members", "first event places the cast");
eq(events[1].type, "look", "second event sets the speaker's face");
eq(events[2].type, "message", "third event reveals the line");

// members event carries the speaker AND the ghost viewer.
const members = events[0];
assert(members.type === "members", "members event is members");
if (members.type === "members") {
  eq(members.members[0], "kyouyama", "members lists the speaker first");
  eq(
    members.members[1],
    GHOST_VIEWER.id,
    "members lists the ghost viewer second",
  );
}

// look event carries the mood (💧 → sad, not neutral → kept).
const look = events[1];
assert(look.type === "look", "look event is look");
if (look.type === "look") {
  eq(look.id, "kyouyama", "look targets the speaker");
  eq(look.look.mood, "sad", "look carries the emoji's mood");
}

// message event: the line, its speaker, and its timestamp.
const message = events[2];
assert(message.type === "message", "message event is message");
if (message.type === "message") {
  eq(message.message.senderId, "kyouyama", "message sender is the speaker");
  eq(
    message.message.senderName,
    "Kazusa Kyouyama",
    "message sender name comes from the cast",
  );
  eq(message.message.text, frame.dialogue, "message text is the line's text");
  eq(message.message.type, "speech", "a chat line is a speech message");
  eq(message.at, 1000, "message carries the `at` timestamp");
}

// --- neutral mood → look mood undefined ---------------------------------

const plainFrame = reactionFrame(MOCK_CAST, {
  speakerId: "sora",
  text: "Just talking.",
});
const plainLook = frameToEvents(plainFrame, 2000, GHOST_VIEWER.id)[1];
assert(plainLook.type === "look", "plain frame emits a look");
if (plainLook.type === "look") {
  eq(plainLook.look.mood, undefined, "neutral mood → look.mood undefined");
}

// --- ghost viewer is on the stage for every frame ------------------------

const plainEvents = frameToEvents(plainFrame, 3000, GHOST_VIEWER.id);
const plainMembers = plainEvents[0];
assert(plainMembers.type === "members", "plain frame emits a members event");
if (plainMembers.type === "members") {
  eq(
    plainMembers.members.includes(GHOST_VIEWER.id),
    true,
    "the ghost viewer is on the stage even for a plain line",
  );
}

// --- different emojis produce different moods ----------------------------

const angryFrame = reactionFrame(MOCK_CAST, {
  speakerId: "kyouyama",
  text: "Never interrupt a tart.",
  emoji: "😠",
});
eq(angryFrame.mood, "angry", "😠 → angry mood");
const angryLook = frameToEvents(angryFrame, 4000, GHOST_VIEWER.id)[1];
assert(angryLook.type === "look", "angry frame emits a look");
if (angryLook.type === "look") {
  eq(angryLook.look.mood, "angry", "😠 → look mood angry");
}

// --- summary --------------------------------------------------------------

console.log(`\n${passed} passed, ${failed} failed`);
if (failed > 0) {
  process.exit(1);
}
