# soundboard-porter — plan

Companion to `projects/soundboard-porter/README.md` (feasibility write-up and
sources). Created 2026-12-19, planning stage, no code yet.

## Decision gates (in order)

1. ~~Owner answers Q1–Q4~~ — **answered 2026-12-19**, recorded in the README:
   Windows-first (Android second, as a remote pad), no bot available (A1 copy
   tool dropped), extract/cache the real soundboard into a Windows
   add-on-style surface, PTT = sound-only.
2. **Round 2 — owner answers Q5/Q6** (add-on shape: standalone overlay vs
   in-client plugin; extraction: DevTools capture vs plugin vs hand-dropped
   files). This picks the extraction tool and the player shell — the only
   remaining blocker before P0.
3. **R1 live test** — demoted to optional: it only matters if round 2 keeps an
   A2-style endpoint helper on the table, which the chosen direction
   currently does not.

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
      (Low priority: A1 is dropped unless bot access appears.)
- [ ] **R6** — Android injection survey: is there any no-root path that feeds
      app audio into Discord Android's mic input (Bluetooth headset-mic
      emulation, Accessibility routes), or is the remote floating pad the only
      honest answer? Decides P5 vs stopping at P4.
- [ ] **R7** — Windows live acceptance on the owner's machine: Discord's
      input follows the virtual cable, mic ducking is click-free, watchdog
      restore works after a killed pad, cable-test proves no system audio
      leaks. (Not verifiable in this sandbox — no Windows audio stack.)

Not verifiable here: this sandbox has no Discord credentials, no guilds and no
network route to Discord's API; R1–R4 are live-account tests to run outside
this repository, results to be recorded back into this file with a date.

## Build phases (Windows-first; start after round 2)

- **P0 — extraction + library** (Q6): a capture walkthrough plus a parser that
  turns a recorded soundboard-sounds gateway payload into library MP3s and an
  index JSON; one recorded capture kept as a fixture so tests run offline.
- **P1 — pad + mixer (Windows):** overlay listing the library with hotkeys,
  output pinned to the virtual cable; mixer with mic ducking, watchdog
  restore, cable-test mode — the Q4 guarantees.
- **P2 — live acceptance on the owner's machine:** run the R7 checklist
  before any daily use.
- **P3 — packaging + docs:** one-command setup per OS, troubleshooting
  (Discord picks the wrong input, echo when Discord output and cable share a
  device), and a short "what this does not do" section.
- **P4 — Android floating pad (remote):** overlay on the phone that triggers
  the Windows pad over the LAN — the feasible Android story from Q1/Q3.
- **P5 — Android standalone (research only):** R6 spike (Bluetooth headset-mic
  emulation / root routes) before any commitment.

A1 copy mode stays dropped unless the owner later gains bot access or Create
Expressions plus a change of mind.

## Explicit non-goals

- No client patches, no Vencord/BetterDiscord plugins (A3) — ToS risk, and the
  mic-injection idea it borrows is already covered by B.
- No user-token automation (A2) without a recorded, explicit owner acceptance
  after R1.
- No claim that any of this behaves like Nitro: sounds played via B arrive as
  microphone audio, not as soundboard entries with emoji/volume controls.
