# soundboard-porter — plan

Companion to `projects/soundboard-porter/README.md` (feasibility write-up and
sources). Created 2026-12-19, planning stage, no code yet.

## Decision gates (in order)

1. **Owner answers Q1–Q4** (OS, server access, route order, PTT semantics —
   listed at the bottom of the README). Everything below depends on them.
2. **R1 live test** (only if the A2/A3 routes are still on the table after
   Q3): does `POST /channels/{channel_id}/send-soundboard-sound` with
   `source_guild_id` answer 200 for a **non-Nitro** account that has
   USE_EXTERNAL_SOUNDS in the target guild, or 403 like the referenced project
   reports? Two test guilds, one non-Nitro test account, one REST call.
3. **Route selection:**
   - Owner controls both guilds + slots free → **A1** (copy tool) is enough;
     B still useful for DMs and guilds they do not control.
   - Q3 says test first and R1 passes → A2 remains possible **only with the
     owner's explicit acceptance** of the self-botting ToS risk; otherwise
     strike it.
   - Everything else → **B** (mic + PTT), which needs no permission from
     Discord at all.

## Research checklist

- [ ] **R1** — Nitro gate: enforced server-side on the send endpoint, or only
      in the client UI? (Docs' permission list vs support FAQ vs prior-art
      403/code 20015 — three sources disagree; needs one live call.)
- [ ] **R2** — auth type of the send endpoint: the docs phrase it as "a voice
      channel **the user** is connected to", which suggests user-token only.
      Can a bot token call it at all? (Decides whether a bot could ever play
      sounds on the owner's behalf.)
- [ ] **R3** — is USE_EXTERNAL_SOUNDS alone sufficient for cross-guild
      playback, or is a Nitro entitlement checked after the permission? (Same
      test as R1, second run with the permission toggled.)
- [ ] **R4** — acquisition: confirm `GET /guilds/{guild_id}/soundboard-sounds`
      returns usable CDN URLs for a bot present in the guild, and that the CDN
      fetch works without special auth. (Feeds both A1 and B.)
- [ ] **R5** — limits audit for the copy path: exact per-guild slot count in
      the owner's servers, and whether re-upload preserves volume/emoji.

Not verifiable here: this sandbox has no Discord credentials, no guilds and no
network route to Discord's API; R1–R4 are live-account tests to run outside
this repository, results to be recorded back into this file with a date.

## Build phases (start only after the gates above)

- **P0 — acquisition tool** (shared by A1 and B): bot lists every guild's
  soundboard sounds, downloads MP3s + metadata (name, volume, emoji, source
  guild) into a local library with a JSON index. Tests with recorded fixtures,
  like the other in-repo companions do — no live Discord calls in CI.
- **P1 — A1 copy mode** (if chosen): push selected sounds into a target guild
  via the create endpoint, dry-run mode that only reports slot usage, conflict
  handling (name already exists / server full).
- **P2 — B player + PTT** (if chosen): tiny player over the local library,
  virtual-cable output, global hotkeys (sound slots + PTT), the gating
  guarantees from the README's diagram, per-OS setup notes.
- **P3 — packaging + docs**: one-command setup per OS, troubleshooting
  (Discord picks the wrong input, echo when Discord output and cable share a
  device), and a short "what this does not do" section (no Nitro emulation
  inside Discord's own UI).

## Explicit non-goals

- No client patches, no Vencord/BetterDiscord plugins (A3) — ToS risk, and the
  mic-injection idea it borrows is already covered by B.
- No user-token automation (A2) without a recorded, explicit owner acceptance
  after R1.
- No claim that any of this behaves like Nitro: sounds played via B arrive as
  microphone audio, not as soundboard entries with emoji/volume controls.
