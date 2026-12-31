/**
 * A mocked cast and a mocked conversation, for driving the ReactionBoard
 * prototype offline. Portrait URLs are placeholders — a real run points them at
 * the character's `portraits.json` images (the same `<mood>` resolution
 * `SceneFigure` uses via `pickPortrait`).
 */

import type { CastMember, ChatLine } from "./emoji-board.ts";

/**
 * Three characters, each with a portrait per mood. The keys match the moods
 * `pickPortrait` resolves; here we keep it simple: one portrait per mood, plus
 * a `default`.
 */
export const MOCK_CAST: readonly CastMember[] = [
  {
    id: "kyouyama",
    name: "Kazusa Kyouyama",
    portraits: {
      neutral: "https://example.test/kyouyama/neutral.png",
      happy: "https://example.test/kyouyama/happy.png",
      sad: "https://example.test/kyouyama/sad.png",
      angry: "https://example.test/kyouyama/angry.png",
      calm: "https://example.test/kyouyama/calm.png",
      default: "https://example.test/kyouyama/neutral.png",
    },
  },
  {
    id: "arona",
    name: "ARONA",
    portraits: {
      neutral: "https://example.test/arona/neutral.png",
      calm: "https://example.test/arona/calm.png",
      default: "https://example.test/arona/neutral.png",
    },
  },
  {
    id: "sora",
    name: "Sora",
    portraits: {
      neutral: "https://example.test/sora/neutral.png",
      happy: "https://example.test/sora/happy.png",
      sad: "https://example.test/sora/sad.png",
      default: "https://example.test/sora/neutral.png",
    },
  },
];

/**
 * The god peeker: a deity that suddenly peeks in to watch the character's
 * chat when the story board is on. It never speaks; it just observes from the
 * stage. Its portrait is a god figure in a real run.
 */
export const GOD_PEEKER: CastMember = {
  id: "god",
  name: "The God",
  portraits: {
    neutral: "https://example.test/god/peeker.png",
    default: "https://example.test/god/peeker.png",
  },
};

/**
 * A mocked conversation. Lines with an emoji are story-board beats (the emoji
 * calls the speaker's expression + accessory); lines without are plain chat.
 * This is the "current chat" the board syncs to.
 */
export const MOCK_CHAT: readonly ChatLine[] = [
  { speakerId: "kyouyama", text: "Huh?! No showdown! Can't you see I'm eating a tart?!" },
  { speakerId: "kyouyama", text: "My tart is sacred. Never interrupt a tart.", emoji: "😠" },
  { speakerId: "sora", text: "Sorry, sorry! I just wanted to see if you'd draw your sword mid-bite.", emoji: "😅" },
  { speakerId: "kyouyama", text: "...Fine. One warning. The tart was almost gone.", emoji: "💧" },
  { speakerId: "sora", text: "I'll buy you a new one. Two, even. Don't be mad.", emoji: "😌" },
  { speakerId: "kyouyama", text: "Two? ...Well. That is a different matter entirely.", emoji: "😂" },
  { speakerId: "arona", text: "Action: Kyouyama slowly sets the tart down, hand still on the hilt.", emoji: "😌" },
];
