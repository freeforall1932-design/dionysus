# soundboard-porter

Use the custom soundboard sounds of **server A** while you are in a voice channel
in **server B**, **without Nitro** — either by **porting the sounds** themselves
into the servers where you use them (Plan A), or by **saving the sounds locally
and playing them through your microphone under push-to-talk (PTT)** so that only
the soundboard sound ever leaves your machine and nothing else can leak (Plan B).

Status: **planning / research — no code yet.** Opened 2026-12-19 with a
feasibility write-up; the open questions below are going back to the owner
before anything is built. Decision logic, phases and the research checklist
live in `projects/soundboard-porter/PLAN.md`.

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
| Server-side cross-server soundboard without Nitro, official means | **Not offered.** Closest official route = A1 (copy sounds per server). |
| Same, via user-token helper or client mod | Technically plausible, **ToS risk**, R1 untested — needs explicit owner decision. |
| Save sounds locally + play through mic with PTT, no leak | **Feasible now.** This is the guaranteed path. |
| Acquisition tool (list + download a guild's sounds) | **Feasible now** with the documented guild soundboard endpoints. |

## Open questions for the owner

1. **Q1 — OS:** which machine(s) runs the player/PTT side (Windows, Linux,
   macOS)? Determines the virtual-cable stack.
2. **Q2 — server access:** does the owner control (or can they add a bot to)
   both server A and server B? Do they already have the original MP3 files, or
   must the tool extract them from A?
3. **Q3 — which route first:** A1 port tool, B mic+PTT player, or first run the
   R1 live test (endpoint vs Nitro gate) before committing?
4. **Q4 — PTT semantics:** while PTT is held, should (a) only the soundboard
   sound pass (mic stays muted), (b) mic and soundboard mix together, or
   (c) two separate keys — one for voice, one for sounds?

## Files

- `projects/soundboard-porter/README.md` — this feasibility write-up.
- `projects/soundboard-porter/PLAN.md` — decision gates, research checklist
  (R1–R4) and build phases.
