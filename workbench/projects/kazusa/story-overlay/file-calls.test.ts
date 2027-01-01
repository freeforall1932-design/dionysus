/**
 * Offline tests for the peek-gated chat → file-calls converter. Run with:
 *
 *   node --experimental-strip-types file-calls.test.ts
 *
 * No test framework, no network, no React. This covers the peek gate (no
 * looking → no file calls), the emoji → expression/accessory "file" calls,
 * and the action → move/interact/sfx file calls.
 */

import {
  EMOJI_EXPRESSIONS,
  expressionFor,
  fileCallsFor,
  lineAt,
  nextLineFor,
  normalizeEmoji,
  toFileCalls,
  describeFileCall,
  type FileCall,
} from "./file-calls.ts";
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
  const a = JSON.stringify(actual);
  const e = JSON.stringify(expected);
  assert(a === e, `${msg} (got ${a}, want ${e})`);
}

function kinds(calls: readonly FileCall[]): string[] {
  return calls.map((c) => c.kind);
}

// --- the peek gate: not looking → no file calls ------------------------

const plainLine = { speakerId: "kyouyama", text: "Just talking." };
eq(fileCallsFor(plainLine, false).length, 0, "not looking → no file calls (plain chat)");
eq(fileCallsFor(plainLine, true).length, 0, "looking at a plain line → still no file calls");

const emojiLine = { speakerId: "kyouyama", text: "Sad.", emoji: "💧" };
eq(fileCallsFor(emojiLine, false).length, 0, "not looking → emoji does NOT trigger file calls");
eq(fileCallsFor(emojiLine, true).length, 2, "looking → emoji triggers expression + accessory calls");

const actionLine = {
  speakerId: "kyouyama",
  text: "Enough.",
  action: { move: "close-distance", target: "sora", interact: "smack", sfx: "smash" },
};
eq(fileCallsFor(actionLine, false).length, 0, "not looking → action does NOT trigger file calls");
eq(
  fileCallsFor(actionLine, true).length,
  3,
  "looking → action triggers move + interact + sfx calls",
);

// --- emoji → expression/accessory file calls ---------------------------

const tear = EMOJI_EXPRESSIONS["💧"];
assert(tear !== undefined, "💧 is in the map");
if (tear !== undefined) {
  eq(tear.mood, "sad", "💧 mood is sad");
  eq(tear.accessory, "water-droplet", "💧 accessory is water-droplet");
}
eq(expressionFor("💧")?.mood, "sad", "expressionFor resolves 💧");
eq(expressionFor(undefined), undefined, "no emoji → no expression");
eq(expressionFor("🚀"), undefined, "unknown emoji → no expression");

const tearCalls = toFileCalls({ speakerId: "kyouyama", text: "...", emoji: "💧" });
eq(kinds(tearCalls), ["expression", "accessory"], "💧 → expression then accessory");
eq(tearCalls[0].kind, "expression", "first call is expression");
if (tearCalls[0].kind === "expression") {
  eq(tearCalls[0].character, "kyouyama", "expression targets the speaker");
  eq(tearCalls[0].mood, "sad", "expression mood is sad");
}
eq(tearCalls[1].kind, "accessory", "second call is accessory");
if (tearCalls[1].kind === "accessory") {
  eq(tearCalls[1].character, "kyouyama", "accessory targets the speaker");
  eq(tearCalls[1].accessory, "water-droplet", "accessory is water-droplet");
}

// An expression with no accessory (😌) → only an expression call.
const calmCalls = toFileCalls({ speakerId: "sora", text: "...", emoji: "😌" });
eq(kinds(calmCalls), ["expression"], "😌 → only an expression call (no accessory)");

// --- action → move/interact/sfx file calls ------------------------------

const smackCalls = toFileCalls(actionLine);
eq(kinds(smackCalls), ["move", "interact", "sfx"], "action → move, interact, sfx in order");
eq(smackCalls[0].kind, "move", "first action call is move");
if (smackCalls[0].kind === "move") {
  eq(smackCalls[0].character, "kyouyama", "move targets the speaker");
  eq(smackCalls[0].move, "close-distance", "move is close-distance");
  eq(smackCalls[0].target, "sora", "move targets sora");
}
eq(smackCalls[1].kind, "interact", "second action call is interact");
if (smackCalls[1].kind === "interact") {
  eq(smackCalls[1].character, "kyouyama", "interact targets the speaker");
  eq(smackCalls[1].action, "smack", "interact is smack");
  eq(smackCalls[1].target, "sora", "interact targets sora");
}
eq(smackCalls[2].kind, "sfx", "third action call is sfx");
if (smackCalls[2].kind === "sfx") {
  eq(smackCalls[2].name, "smash", "sfx is smash");
}

// A move with no target (back-and-forth) → just a move call.
const swayCalls = toFileCalls({
  speakerId: "kyouyama",
  text: "...",
  action: { move: "back-and-forth" },
});
eq(kinds(swayCalls), ["move"], "back-and-forth → only a move call");
if (swayCalls[0].kind === "move") {
  eq(swayCalls[0].move, "back-and-forth", "move is back-and-forth");
  eq(swayCalls[0].target, undefined, "back-and-forth has no target");
}

// --- a line can combine emoji + action ---------------------------------

const comboLine = {
  speakerId: "kyouyama",
  text: "Enough.",
  emoji: "😠",
  action: { interact: "smack", target: "sora", sfx: "smash" },
};
const comboCalls = toFileCalls(comboLine);
eq(
  kinds(comboCalls),
  ["expression", "accessory", "interact", "sfx"],
  "emoji + action → expression, accessory, interact, sfx",
);

// --- describeFileCall --------------------------------------------------

const names = Object.fromEntries(MOCK_CAST.map((m) => [m.id, m.name]));
eq(
  describeFileCall({ kind: "expression", character: "kyouyama", mood: "sad" }, names),
  "Kazusa Kyouyama — face: sad",
  "describe expression",
);
eq(
  describeFileCall({ kind: "move", character: "kyouyama", move: "close-distance", target: "sora" }, names),
  "Kazusa Kyouyama closes in on Sora (close-distance)",
  "describe move with target",
);
eq(
  describeFileCall({ kind: "move", character: "kyouyama", move: "back-and-forth" }, names),
  "Kazusa Kyouyama moves back-and-forth",
  "describe move without target",
);
eq(
  describeFileCall({ kind: "interact", character: "kyouyama", action: "smack", target: "sora" }, names),
  "Kazusa Kyouyama smack Sora",
  "describe interact with target",
);
eq(
  describeFileCall({ kind: "sfx", name: "smash" }, names),
  "SFX: smash",
  "describe sfx",
);

// --- the mocked conversation: peek gate holds for every line ------------

for (const line of MOCK_CHAT) {
  eq(
    fileCallsFor(line, false).length,
    0,
    `not looking → no file calls for "${line.text}"`,
  );
}
const peeked = MOCK_CHAT.map((l) => fileCallsFor(l, true));
const totalCalls = peeked.reduce((n, c) => n + c.length, 0);
assert(totalCalls > 0, "peeking the mocked conversation produces file calls");

// --- emoji normalization: VS16 + skin tones resolve like the base emoji ---

eq(normalizeEmoji("😂️"), "😂", "VS16 variation selector is stripped");
eq(normalizeEmoji("😂🏽"), "😂", "skin-tone modifier is stripped");
eq(expressionFor("😂️"), expressionFor("😂"), "VS16 emoji resolves to the same expression");
eq(expressionFor("😂🏽"), expressionFor("😂"), "skin-tone emoji resolves to the same expression");
eq(expressionFor("💧️"), expressionFor("💧"), "VS16 droplet resolves to the same expression");
eq(expressionFor("🙂"), undefined, "unmapped emoji still resolves to undefined");
eq(expressionFor("lol 😂"), expressionFor("😂"), "embedded emoji resolves to the expression");
eq(expressionFor("haha 😂🏽!"), expressionFor("😂"), "embedded skin-tone emoji resolves too");
eq(
  fileCallsFor({ speakerId: "kyouyama", text: "Haha 😂", emoji: undefined }, true).length,
  2,
  "peeking a line with an embedded emoji produces expression + accessory calls",
);
eq(
  fileCallsFor({ speakerId: "kyouyama", text: "Haha 😂" }, false).length,
  0,
  "embedded emoji still respects the peek gate",
);

// --- nextLineFor: cast-strip cycles through a speaker's beats ---------------

const cyclingLines = [
  { speakerId: "a", text: "a1" },
  { speakerId: "b", text: "b1" },
  { speakerId: "a", text: "a2" },
  { speakerId: "a", text: "a3" },
];
eq(nextLineFor([], 0, "a"), -1, "empty scene → -1");
eq(nextLineFor(cyclingLines, 0, "a"), 2, "click from a1 → a2 (not a1 again)");
eq(nextLineFor(cyclingLines, 2, "a"), 3, "click from a2 → a3");
eq(nextLineFor(cyclingLines, 3, "a"), 0, "click from a3 wraps to a1");
eq(nextLineFor(cyclingLines, 0, "b"), 1, "click for b → b1");
eq(nextLineFor(cyclingLines, 0, "c"), -1, "speaker with no lines → -1");

// --- lineAt: empty scenes and clamping (PeekBoard crash regression) -------

eq(lineAt([], 0), undefined, "empty scene → undefined (no lines[-1] crash)");
eq(lineAt(MOCK_CHAT, 0)?.text, MOCK_CHAT[0]?.text, "index 0 → first line");
eq(lineAt(MOCK_CHAT, 999)?.text, MOCK_CHAT[MOCK_CHAT.length - 1]?.text, "oversize index clamps to last line");
eq(lineAt(MOCK_CHAT, -5)?.text, MOCK_CHAT[0]?.text, "negative index clamps to first line");

// --- summary --------------------------------------------------------------

console.log(`\n${passed} passed, ${failed} failed`);
if (failed > 0) {
  process.exit(1);
}
