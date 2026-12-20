# soundboard-porter — plan

Companion to `projects/soundboard-porter/README.md` (feasibility write-up and
sources). Created 2026-12-19, planning stage, no code yet.

## Decision gates (in order)

1. ~~Owner answers Q1–Q4~~ — **answered 2026-12-19**, recorded in the README:
   Windows-first (Android second, as a remote pad), no bot available (A1 copy
   tool dropped), extract/cache the real soundboard into a Windows
   add-on-style surface, PTT = sound-only.
2. ~~Round 2 — owner answers Q5/Q6~~ — **answered 2026-12-19**: both UI
   shapes but easiest first (→ standalone overlay), all three extraction
   routes researched with the easiest first (→ DevTools capture; hand-drop
   supported in parallel), remainder archived. Research table and archive
   list live in the README ("Round 2 outcome").
3. **First real capture (owner's machine):** run the README walkthrough and
   confirm the live frame matches the fixture (R4). P1 is already built; its
   own gate is the R7 live checklist below.
4. **R1 live test** — demoted to optional: it only matters if someone later
   revives an A2-style endpoint helper, which the chosen direction does not
   build.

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
- [ ] **R4** — first live capture: confirm the real `SOUNDBOARD_SOUNDS`
      frame matches the fixture's shape, and that the CDN fetch works from
      the owner's machine without auth (docs say public; unreachable from
      this sandbox). A1's bot REST list endpoint became irrelevant once bot
      access was ruled out.
- [ ] **R5** — limits audit for the copy path: exact per-guild slot count in
      the owner's servers, and whether re-upload preserves volume/emoji.
      (Low priority: A1 is dropped unless bot access appears.)
- [ ] **R6** — Android injection survey: is there any no-root path that feeds
      app audio into Discord Android's mic input (Bluetooth headset-mic
      emulation, Accessibility routes), or is the remote floating pad the only
      honest answer? Decides P5 vs stopping at P4.
- [ ] **R7** — Windows live acceptance on the owner's machine: mic passes
      through the pad into the cable (Discord input = CABLE Output), ducking
      is click-free and reaches true silence, a stuck clip is stopped by the
      watchdog, a killed pad is survivable via the mic escape hatch, and the
      cable-test tone moves Discord's meter while no system audio ever does.
      (Not verifiable in this sandbox — no Windows audio stack.)

Not verifiable here: this sandbox has no Discord credentials, no guilds and no
network route to Discord's API; R1–R4 are live-account tests to run outside
this repository, results to be recorded back into this file with a date.

## Build phases (Windows-first; start after round 2)

- **P0 — extraction + library** ✅ **shipped 2026-12-19**: capture walkthrough
  (README), tolerant gateway-payload parser, CDN downloader with injectable
  fetch, hand-drop indexer, fixture-based offline tests registered in
  skills-gate. Awaiting the first real capture from the owner's machine (R4).
- **P1 — pad + mixer (Windows)** ✅ **shipped 2026-12-19, pending live test
  (R7):** overlay listing the library with hotkeys, output pinned to the
  virtual cable; software mixer with click-free mic ducking (Q4 guarantees),
  watchdog stop, cable-test mode — 60 offline tests in skills-gate. The
  Windows audio/UI/hotkey layers are compile-checked only in this sandbox.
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
