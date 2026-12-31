/**
 * A mocked cast and a mocked conversation, for driving the PeekBoard prototype
 * offline. The conversation is the "part of the city" the user peeks at.
 */

import type { CastMember, ChatLine } from "./file-calls.ts";

/** Three characters in the scene (the user peeks at their conversation). */
export const MOCK_CAST: readonly CastMember[] = [
  { id: "kyouyama", name: "Kazusa Kyouyama" },
  { id: "arona", name: "ARONA" },
  { id: "sora", name: "Sora" },
];

/**
 * A mocked conversation. Plain lines are just chat. Lines with an emoji call
 * the speaker's expression/accessory "file." Lines with an `action` describe
 * movement/interaction the storyboard renders as file calls when the user
 * peeks — e.g. closing the distance and smacking, with a smash SFX.
 */
export const MOCK_CHAT: readonly ChatLine[] = [
  { speakerId: "kyouyama", text: "Huh?! No showdown! Can't you see I'm eating a tart?!" },
  { speakerId: "kyouyama", text: "My tart is sacred. Never interrupt a tart.", emoji: "😠" },
  { speakerId: "sora", text: "Sorry! I just wanted to see if you'd draw your sword mid-bite.", emoji: "😅" },
  { speakerId: "kyouyama", text: "...Fine. One warning.", emoji: "💧" },
  {
    speakerId: "kyouyama",
    text: "Enough.",
    action: { move: "close-distance", target: "sora", interact: "smack", sfx: "smash" },
  },
  { speakerId: "sora", text: "Ow! I'll buy you a new tart. Two, even.", emoji: "😌" },
  {
    speakerId: "kyouyama",
    text: "Two? ...Well. That is a different matter entirely.",
    emoji: "😂",
    action: { move: "back-and-forth" },
  },
];
