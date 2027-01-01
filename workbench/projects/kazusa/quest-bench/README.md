# Kivotos Quest Test Bench

A compact, dependency-free web bench for testing a quest-like interaction loop:
click a quest for instructions, record actions, inspect the complete event log,
and see the test list update automatically.

## Run

```sh
cd workbench/projects/kazusa/quest-bench
npm start                 # http://localhost:4173 (binds 0.0.0.0)
npm test                  # hermetic engine + HTTP tests
npm run import-session    # optional: import prior handoff/worklist tasks
```

The browser uses relative `/api/...` URLs. `PORT` and `HOST` can override the
server defaults. By default the server keeps the complete event stream in
memory **and** appends it to the Git-ignored `.state/events.jsonl` file. The
JSONL file is reloaded on startup, so events survive a server restart.
`QUEST_LOG_PATH` can override the file location. **Export JSON** includes both
the complete `events` stream and the action-only `log`; **Reset log** clears
both the memory and JSONL copies.

`npm run import-session` reads `../SESSION_HANDOFF.md` and `../WORKLIST.md`,
extracts the handoff's immediate next steps and all unchecked worklist items,
and posts them as full-text task events. It requires the server to be running;
`QUEST_BENCH_URL` can override the default `http://127.0.0.1:4173`. Stable task
IDs prevent duplicate imports. These are historical task records, not a claim
that every item is still current—some worklist entries have conflicting
checked/unchecked status elsewhere in the document.

## Automatic event logging and its boundary

The logger automatically records:

- quest actions submitted through the UI or `POST /api/actions`;
- semantic UI events such as tab changes and JSON export;
- conversation, task, and runtime events submitted to `POST /api/events` by an
  adapter or integration.

A generic event can contain full `message`, `task`, or `payload` content. Each
text field is bounded at 100,000 characters and the HTTP body at 1 MB. For
example:

```json
{
  "source": "conversation",
  "actor": "user",
  "type": "message",
  "message": "Full earlier question or response text"
}
```

Generic events are stored in `events` but never in the action-only `log`, so a
conversation or runtime event cannot accidentally satisfy a quest objective.
Real Kazusa actions intended as player/NPC evidence should instead be translated
by an adapter into `/api/actions` with the appropriate `actor` and `source`.

**This bench does not automatically observe Arena chat, keystrokes, network
reads, or a live Kazusa process.** Arena conversation capture requires a
connector or transcript import; real Kazusa capture requires a real adapter and
runtime. The `/api/events` endpoint is an ingestion boundary, not evidence that
such a connection exists. Full text is stored locally and in exports; do not
submit passwords, API keys, or other secrets.

## What the quest tests

The single authored quest, **Abydos Task Force briefing**, has four ordered
objectives:

1. Talk to Hoshino Takanashi.
2. Visit Abydos High School.
3. Report to Nonomi Izayoi.
4. Confirm with Ayane Okusora.

The names and IDs come from the pinned Kivotos world package. The quest itself
is **authored for this test bench**, not an official Kivotos story quest. The
source manifest in `src/quest-data.mjs` records:

- repository: `https://github.com/openrp-worlds/kazusa-cute-and-funny-world-of-kivotos.git`
- tag: `v1.0.0`
- commit: `949b60d7e7d6dfd042f0e0dc69cadae3b49adf5f`
- registry page: `https://openrp.ai/breados17/cute-and-funny-world-of-kivotos`

## Action log and evaluation

Actions can be recorded from the UI or sent to the same endpoint by another
harness:

```json
{
  "type": "talk",
  "target": "hoshino-takanashi",
  "details": "Briefing check",
  "actor": "player",
  "source": "external-adapter"
}
```

```sh
curl -X POST http://127.0.0.1:4173/api/actions \
  -H 'content-type: application/json' \
  -d '{"type":"talk","target":"Hoshino","details":"Briefing check","actor":"player"}'
```

Supported normalized types are `talk`, `visit`, and `custom`; common aliases
such as `message`/`send` and `move`/`travel` are accepted. Names and IDs are
normalized explicitly. Unknown targets remain in the raw action log but cannot
pass an objective. Only entries with `actor: "player"` count as quest evidence;
an NPC event must use a different actor (for example `actor: "npc"`) and remains
in the raw log without completing a player objective. Objectives are evaluated
in test-list order, so an early action for a later step does not count until it
is repeated after its prerequisite.

Endpoints:

- `GET /api/state` — quests, action-only `log`, complete `events`, counts, and persistence mode
- `POST /api/actions` — record one quest action
- `POST /api/events` — record a conversation, task, UI, or adapter event
- `POST /api/reset` — clear the complete event log and test results
- `GET /api/export` — download the complete JSON evidence
- `GET /api/health` — liveness

## Runtime audit / boundary

The upstream Kazusa source reviewed at `6dfdbc2b057aedb3cd97a135a773835aff70c3f1`
has messaging, location, timeline, SSE, and recorder modules. It does **not** have
a dedicated quest/mission or quest-test-result module in the reviewed tree.
`KAZUSA_RECORD=1` records model prompts/calls/replies and memory writes; it is
not a normalized user-action quest log. The existing SSE/timeline APIs can provide
some observable events, but an adapter is still needed to translate them into the
action schema above.

Therefore this bench logs actions and events submitted through its own UI/API or
an explicit ingestion integration. It does not directly control Kazusa, and it
does not claim to capture arbitrary actions from a live game without an adapter.
The full Kivotos world import/startup also was not executed in this sandbox; use
the separate [Kivotos launcher](../scripts/kivotos_miniature.sh) owner-machine
path for that real-runtime test.
