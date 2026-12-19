# soundboard-porter

Use the custom soundboard sounds of **server A** while you are in a voice channel
in **server B**, **without Nitro** — either by **porting the sounds** themselves
into the servers where you use them (Plan A), or by **saving the sounds locally
and playing them through your microphone under push-to-talk (PTT)** so that only
the soundboard sound ever leaves your machine and nothing else can leak (Plan B).

Status: **planning / research — no code yet.** Opened 2026-12-19 with a
feasibility write-up; the owner's first-round answers are recorded below and
the build order is **Windows-first**. Decision logic, phases and the research
checklist live in `projects/soundboard-porter/PLAN.md`.

## The problem

Discord's soundboard is per-server: every guild holds its own set of custom
sounds (8 slots at base level, 24/36/48 at boost tiers 1/2/3, MP3 only, 512 KB
and about 5 seconds max). Using a sound **inside** the server it belongs to is
free; using a sound **across** servers is a paid Nitro feature. The owner wants
the Nitro behaviour without Nitro — effectively "act like I am in server A's
voice channel (where the sound lives) while actually sitting in server B's
voice channel" — and, if that cannot be done cleanly, wants the fallback:
keep a local sound library and play it into the mic with PTT so there is no
sound leak, only the soundboard sound.

## What Discord allows today (verified 2026-12-19)

| Fact | Source |
|---|---|
| Cross-server soundboard use requires an active Nitro subscription; using a server's own sounds inside that server does not | [Discord Support: Discord Soundboard Guide](https://support.discord.com/hc/en-us/articles/12612888127767-Discord-Soundboard-Guide-Using-Adding-and-Managing-Sounds) |
| REST: `POST /channels/{channel_id}/send-soundboard-sound` with body `{ sound_id, source_guild_id? }` — `source_guild_id` is documented as "required to play sounds from different servers"; needs SPEAK + USE_SOUNDBOARD (+ USE_EXTERNAL_SOUNDS when the sound is from another guild); the caller must be connected to the channel and not deaf/muted/suppressed | [Discord docs: Soundboard resource](https://docs.discord.com/developers/resources/soundboard) |
| The endpoint's documented requirements **never mention Nitro** — they only mention permissions. This contradicts the support FAQ and is open question R1 below | same docs page |
| A guild's sounds can be listed (`GET /guilds/{guild_id}/soundboard-sounds`), created (`POST`, needs CREATE_GUILD_EXPRESSIONS, base64 MP3/OGG ≤ 512 KB ≤ 5.2 s) and fetched from the CDN at `https://cdn.discordapp.com/soundboard-sounds/{sound_id}` | same docs page |
| Prior art reports the server rejecting cross-guild playback for non-Nitro users with HTTP 403 (code 20015), and works around it by routing the sound out **as microphone input** instead | [ExternalSoundboard (Vencord/BetterDiscord)](https://github.com/Ivan-Ryukendo/ExternalSoundboard) |
| Nitro is also required for entrance sounds and for DM/group-DM calls; permissions Use Soundboard / Use External Sounds gate playing | Discord support + docs above |

Not verifiable here: this sandbox has no Discord account, no guilds and no
network route to Discord's API, so R1 (does the endpoint itself enforce the
Nitro gate, or only the client UI?) can only be settled with a live test
account — see `projects/soundboard-porter/PLAN.md`.

## Plan A — port the soundboard across servers (no Nitro)

| Variant | How it works | Feasibility | ToS status |
|---|---|---|---|
| **A1. Copy the sounds into each target server** (recommended A-route) | A bot with CREATE_GUILD_EXPRESSIONS in server B lists server A's sounds, downloads them from the CDN, and re-uploads them into B (or the owner re-uploads manually — zero code). B then *owns* the sounds, so every member plays them there for free, exactly like native sounds. | **Works today** with documented endpoints. Cost: each copy consumes a slot in the target server (8/24/36/48), and the bot needs Create Expressions in every target guild. | Clean — official bot API. |
| **A2. Hotkey helper that calls `send-soundboard-sound` with `source_guild_id`** | A local helper acts as your account and tells Discord "play sound X (from guild A) here in guild B" — the true "act like I'm in that server" behaviour. | **Unknown until R1/R3 are tested.** Docs list only permission requirements; support FAQ says Nitro; prior art says 403. | Automation of a user account (self-botting) violates Discord's ToS regardless of whether the endpoint answers 200 — owner's risk acceptance required before any build. |
| **A3. Client mod that unlocks the button** (Vencord/BetterDiscord, e.g. ExternalSoundboard) | Patches the client so cross-server sounds are clickable; the referenced project then plays them via mic loopback rather than the soundboard endpoint. | Exists and is tested on Windows by that project. | Client mods violate Discord's ToS; account-action risk. Off the table unless the owner explicitly accepts it. |
| **A4. Two accounts / "be in A's VC" tricks** | Alt account sits in server A, its audio is captured and fed into your mic in server B. | Technically possible but the sound only ever *plays* in A unless re-routed anyway — it collapses into Plan B with extra moving parts. | No ToS issue for the capture itself, but pointless complexity; not recommended. |

> **2026-12-19 update (Q2):** the owner cannot add a bot to these servers, so
> A1's automated copy tool is **off the table**. Manual re-upload survives only
> if the owner holds Create Expressions in the target server; otherwise
> acquisition happens client-side (see the chosen direction below).

**Verdict on A:** the literal request — one sound library, server-side playback
in any server, no Nitro, no risk — is not offered by Discord. The only clean
"porting" route is **A1** (make every target server host the sounds). A2/A3
approximate the original wish but trade ToS safety for it.

## Plan B — save the sounds, play them through the mic under PTT (the no-leak fallback)

Fully feasible on every desktop OS, no Nitro, no bot, no client mod, works in
any server and in DMs, because the sound never travels through Discord's
soundboard at all — it travels as your microphone input.

```
                     ┌──────────────────────────────┐
  sound hotkeys ───▶ │  player (local MP3 library)  │──┐
                     └──────────────────────────────┘  │   only these two
                     ┌──────────────────────────────┐  │   ever enter the
  PTT hotkey ──────▶ │  gate: mic while PTT held    │──┤   virtual cable
  real microphone ─▶ │  (never system audio)        │  │
                     └──────────────────────────────┘  ▼
                                          ┌────────────────────────┐
                                          │ virtual audio device   │
                                          │ (Discord input device) │
                                          └────────────────────────┘
```

No-leak guarantees by construction:

- Discord's input device is the **dedicated virtual cable** only; system audio,
  Discord's own playback and the browser are never routed into it.
- The real microphone enters the cable **only while PTT is held** (or never, if
  the owner wants soundboard-only — open question Q4).
- The soundboard player writes into the cable **only while a sound is playing**.
- Nothing else can be heard because nothing else is connected — unlike "Stereo
  Mix"/loopback-of-speakers, which is exactly the leak the referenced project
  warns about.

Per-OS pieces (to be confirmed against the owner's machines, Q1):

| OS | Virtual device | PTT hotkey |
|---|---|---|
| Windows | VB-Cable (or VoiceMeeter) — Discord input = CABLE Input | global keyboard hook |
| Linux | PipeWire null sink + loopback; Discord input = that sink's monitor | evdev/global shortcut |
| macOS | BlackHole 2ch (+ aggregate device) | global hotkey |

Sound acquisition for the library: a small bot reads
`GET /guilds/{guild_id}/soundboard-sounds` in every guild the owner is in and
downloads each CDN URL (or the owner supplies original MP3s). This step is
shared with A1 — the acquisition tool is the same either way.

## Feasibility summary

| Goal | Verdict |
|---|---|
| Server-side cross-server soundboard without Nitro, official means | **Not offered.** Closest official route = A1 (copy sounds per server) — unavailable without bot access (2026-12-19), leaving manual re-upload only if permissions allow. |
| Same, via user-token helper or client mod | Technically plausible, **ToS risk**, R1 untested — needs explicit owner decision. |
| Save sounds locally + play through mic with PTT, no leak | **Feasible now.** This is the guaranteed path. |
| Acquisition tool (list + download a guild's sounds) | **Feasible now** with the documented guild soundboard endpoints. |

## Owner decisions — round 1 (2026-12-19)

| # | Question | Answer |
|---|---|---|
| Q1 | OS for the player/PTT side | **Windows and Android, Windows first** (order forced by feasibility — see below) |
| Q2 | Bot access / original files | **No bot can be added** to the servers; originals availability not stated |
| Q3 | Route | **Cache/extract the server's real soundboard** and interact with it like the real thing — a Windows "add-on"-style surface; Android later, maybe a floating pad |
| Q4 | PTT semantics | **Sound-only** — while PTT is held, only the soundboard sound is transmitted, never the mic |

**Why Windows first (answering Q1):** Windows has a solved, safe injection
path — a virtual cable (VB-Cable) plus a global hotkey, no root, no client
mods. Android's Discord app does not let an app choose the input device, and
feeding app audio into the mic stream needs root or a Bluetooth headset-mic
emulation — research-heavy and fragile. The feasible Android story is a
**floating pad that remote-controls the Windows player** over the LAN; true
phone-only playback is a separate research spike (PLAN.md R6).

## Chosen direction — Windows v1

1. **Extract (one-time per server).** Read the real soundboard listing out of
   Discord's own gateway traffic (DevTools → Network → WebSocket → the
   soundboard-sounds payload) and parse it into a local `library/` of MP3s
   (CDN URLs) plus a JSON index: name, emoji, volume, source guild. Read-only,
   no client modification, no user-token automation, no bot.
2. **The pad (the "add-on").** An always-on-top Windows overlay that mirrors
   the real soundboard — names, emoji, hotkeys — and plays library entries
   **only into the virtual cable**. The exact form (standalone overlay vs
   in-client plugin) is second-round question Q5 below.
3. **Routing and gating (implements Q4).** Discord's input device is set to
   the virtual cable once. The mixer keeps the real microphone flowing into
   the cable so everyday talking is unchanged, **ducks the microphone while a
   sound plays** so a held PTT carries only the soundboard sound, and never
   connects system audio to the cable — the no-leak guarantee holds by
   construction. If Discord-side PTT is used for talking, holding it while the
   pad fires a clip composes exactly as Q4 describes; an optional macro can
   hold it for the clip's duration.
4. **Fail-safes.** A watchdog restores the input device and mixer state if the
   pad crashes mid-playback, plus a cable-test mode that proves no other audio
   path exists before first real use.

Not verifiable here: this sandbox has no Windows audio stack and no Discord
session — device routing, ducking and watchdog behaviour are marked for a live
acceptance test on the owner's machine (PLAN.md R7).

## Still open — round 2

- **Q5 — shape of the Windows "add-on":** standalone overlay outside Discord
  (no client modification, recommended) vs a Vencord/BetterDiscord-style
  in-client plugin (closest to the real soundboard feel, but a client mod and
  an account risk) vs both.
- **Q6 — extraction route:** guided DevTools capture (manual once per server,
  read-only), plugin-based auto-extraction (only if Q5 chooses a mod), or the
  owner hand-drops original MP3s into the library.

## Files

- `projects/soundboard-porter/README.md` — this feasibility write-up.
- `projects/soundboard-porter/PLAN.md` — decision gates, research checklist
  (R1–R4) and build phases.
