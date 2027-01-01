/**
 * The compact bench uses real Kivotos identifiers, but its quest is authored
 * for testing. It is not an official Kivotos story quest.
 */
export const WORLD_SOURCE = Object.freeze({
  name: "Kivotos",
  repository: "https://github.com/openrp-worlds/kazusa-cute-and-funny-world-of-kivotos.git",
  tag: "v1.0.0",
  commit: "949b60d7e7d6dfd042f0e0dc69cadae3b49adf5f",
  registryPage: "https://openrp.ai/breados17/cute-and-funny-world-of-kivotos",
  pages: [
    "shared/wiki/characters/hoshino-takanashi.md",
    "shared/wiki/characters/nonomi-izayoi.md",
    "shared/wiki/characters/ayane-okusora.md",
    "shared/wiki/concepts/abydos_school.md",
    "shared/wiki/concepts/abydos_district.md",
  ],
});

export const CHARACTERS = Object.freeze([
  {
    id: "hoshino-takanashi",
    name: "Hoshino Takanashi",
    shortName: "Hoshino",
    role: "Abydos Student Council President and Foreclosure Task Force chair",
  },
  {
    id: "nonomi-izayoi",
    name: "Nonomi Izayoi",
    shortName: "Nonomi",
    role: "Abydos High School second-year and Task Force member",
  },
  {
    id: "ayane-okusora",
    name: "Ayane Okusora",
    shortName: "Ayane",
    role: "Abydos Task Force secretary and budget keeper",
  },
]);

export const PLACES = Object.freeze([
  {
    id: "abydos_school",
    name: "Abydos High School",
    role: "Real Kivotos place identifier used by the location test",
  },
  {
    id: "abydos_district",
    name: "Abydos District",
    role: "Real Kivotos district identifier available for additional tests",
  },
]);

export const QUESTS = Object.freeze([
  {
    id: "abydos-briefing",
    title: "Abydos Task Force briefing",
    summary: "A four-step authored test quest for conversation, location, ordering, and evidence logging.",
    canonical: false,
    objectives: [
      {
        id: "brief",
        label: "Speak with Hoshino",
        action: "talk",
        target: "hoshino-takanashi",
        instruction: "Send Hoshino a direct test message saying “Briefing check”. The logger must record talk → hoshino-takanashi.",
      },
      {
        id: "inspect",
        label: "Visit Abydos High School",
        action: "visit",
        target: "abydos_school",
        after: "brief",
        instruction: "Record a visit to Abydos High School after the Hoshino message. Use the real place ID abydos_school.",
      },
      {
        id: "report",
        label: "Report to Nonomi",
        action: "talk",
        target: "nonomi-izayoi",
        after: "inspect",
        instruction: "Send Nonomi the report “School visit complete” after recording the school visit.",
      },
      {
        id: "confirm",
        label: "Confirm with Ayane",
        action: "talk",
        target: "ayane-okusora",
        after: "report",
        instruction: "Send Ayane “Briefing complete” after Nonomi’s report. All four test-list items should then pass.",
      },
    ],
  },
]);

/** Accepted input aliases are explicit; unknown targets never pass an objective. */
export const ACTION_ALIASES = Object.freeze({
  message: "talk",
  send: "talk",
  chat: "talk",
  talk: "talk",
  move: "visit",
  travel: "visit",
  location: "visit",
  visit: "visit",
  inspect: "visit",
  custom: "custom",
  other: "custom",
});

const targetAliases = {};
for (const character of CHARACTERS) {
  for (const name of [character.id, character.shortName, character.name]) {
    targetAliases[name.toLowerCase()] = character.id;
  }
}
for (const place of PLACES) {
  for (const name of [place.id, place.name]) {
    targetAliases[name.toLowerCase()] = place.id;
  }
}
targetAliases["abydos school"] = "abydos_school";

export const TARGET_ALIASES = Object.freeze(targetAliases);
