/**
 * Offline tests for the emoji-driven reaction board logic. Run with:
 *
 *   node --experimental-strip-types emoji-board.test.ts
 *
 * No test framework, no network, no React: plain assertions over a mocked cast
 * and conversation. This covers the "conversation calls the file" map and the
 * frame computed from one chat line.
 */

import {
  NEUTRAL_MOOD,
  EMOJI_EXPRESSIONS,
  expressionFor,
  reactionFrame,
} from "./emoji-board.ts";
import { MOCK_CAST, MOCK_CHAT } from "./mock-cast.ts";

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

// --- the emoji → expression map ----------------------------------------

// The requested example: 💧 = sad/dejected with one big water droplet.
const tear = EMOJI_EXPRESSIONS["💧"];
assert(tear !== undefined, "💧 is in the map");
if (tear !== undefined) {
  eq(tear.mood, "sad", "💧 mood is sad");
  eq(tear.accessory, "water-droplet", "💧 accessory is water-droplet");
}

// 😅 = sheepish/embarrassed.
const sheepish = EMOJI_EXPRESSIONS["😅"];
assert(sheepish !== undefined, "😅 is in the map");
if (sheepish !== undefined) {
  eq(sheepish.mood, "embarrassed", "😅 mood is embarrassed");
}

// A no-accessory expression (😌 = calm, just a face).
const calm = EMOJI_EXPRESSIONS["😌"];
assert(calm !== undefined, "😌 is in the map");
if (calm !== undefined) {
  eq(calm.mood, "calm", "😌 mood is calm");
  eq(calm.accessory, undefined, "😌 has no accessory");
}

eq(expressionFor("💧")?.mood, "sad", "expressionFor resolves 💧");
eq(expressionFor(undefined), undefined, "no emoji → no expression");
eq(expressionFor("🚀"), undefined, "unknown emoji → no expression");
eq(NEUTRAL_MOOD, "neutral", "neutral mood constant");

// --- reactionFrame: a line with an emoji is a story beat ---------------

const kyouyamaLine = { speakerId: "kyouyama", text: "...Fine.", emoji: "💧" };
const frame = reactionFrame(MOCK_CAST, kyouyamaLine);
eq(frame.speaker.id, "kyouyama", "frame resolves the speaker");
eq(frame.mood, "sad", "frame mood comes from the emoji");
eq(frame.accessory, "water-droplet", "frame accessory comes from the emoji");
eq(frame.dialogue, "...Fine.", "frame dialogue is the line text");
eq(frame.isStory, true, "a line with an emoji is a story beat");

// --- reactionFrame: a line without an emoji is plain chat ---------------

const plainLine = { speakerId: "sora", text: "Just talking." };
const plainFrame = reactionFrame(MOCK_CAST, plainLine);
eq(plainFrame.speaker.id, "sora", "plain frame resolves the speaker");
eq(plainFrame.mood, NEUTRAL_MOOD, "plain frame mood is neutral");
eq(plainFrame.accessory, undefined, "plain frame has no accessory");
eq(plainFrame.dialogue, "Just talking.", "plain frame dialogue is the text");
eq(plainFrame.isStory, false, "a line without an emoji is not a story beat");

// --- reactionFrame: unknown speaker still renders a frame --------------

const unknownLine = { speakerId: "nobody", text: "A line from no one.", emoji: "😂" };
const unknownFrame = reactionFrame(MOCK_CAST, unknownLine);
eq(unknownFrame.speaker.id, "nobody", "unknown speaker id is kept");
eq(unknownFrame.mood, "happy", "unknown speaker mood comes from the emoji");
eq(unknownFrame.isStory, true, "unknown speaker with emoji is a story beat");

// --- the mocked conversation: each emoji line is a beat -----------------

const beats = MOCK_CHAT.filter((l) => l.emoji !== undefined);
assert(beats.length > 0, "the mocked conversation has emoji beats");
for (const beat of beats) {
  const f = reactionFrame(MOCK_CAST, beat);
  assert(f.isStory, `emoji line "${beat.text}" is a story beat`);
  assert(f.accessory !== undefined || EMOJI_EXPRESSIONS[beat.emoji!].accessory === undefined,
    `emoji line "${beat.text}" resolves its expression`);
}
// And at least one plain (non-story) line exists too.
const plains = MOCK_CHAT.filter((l) => l.emoji === undefined);
assert(plains.length > 0, "the mocked conversation has plain chat lines");

// --- summary --------------------------------------------------------------

console.log(`\n${passed} passed, ${failed} failed`);
if (failed > 0) {
  process.exit(1);
}
