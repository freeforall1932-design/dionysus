# Artifact inspection — what is actually in the Drive archive

**Date:** 2026-11-30 · **Source:** owner-supplied `source.7z.001…011` (11 parts,
263.4 MB) from Google Drive · **Extracted to** `/tmp/tv` (outside the repo;
nothing from it is committed) · **Status:** CP-R activated, this is its finding.

Everything below is **packaging metadata, file sizes and version strings**. No
TradingView source, no decompiled logic, no assets were copied into this
repository, and none will be (see `constraints.md` §1, §4).

## 1. Archive integrity

| Measure | Value |
|---|---|
| Parts | 11 (25,165,824 B ×10 + 11,750,639 B) |
| Concatenated | `source.7z` = 263,408,879 B |
| Entries | 4,882 |
| Uncompressed | 843.1 MB |
| Extracted on disk | 818 MB |
| Extractor | `py7zr` 1.1.4 in a venv (no 7-Zip on this box) |

**Partial-extraction warning:** 4,882 entries include ~200 Android sticker
`.webp` files whose recorded size is **0** — they extract as empty files. A
7-Zip build with its own codecs may recover them. The archive is usable for
structure and the large payloads; treat tiny binaries as unverified.

## 2. What the archive contains

Three payloads:

```
TradingView/                       ← Windows MSIX, expanded (Electron/Chromium)
TradingView [1.20.87.2.1002610]/   ← Android, base APK expanded as a directory
deb/                               ← Debian package, expanded (control/ + data/)
```

### 2a. Windows MSIX — `TradingView.Desktop` 3.5.1.8500

x64, `ProcessorArchitecture="x64"`, `EntryPoint="Windows.FullTrustApplication"`,
capabilities `runFullTrust` + `packageManagement`, dependencies
`Windows.Desktop 10.0.19042.0+` and `Microsoft.VCLibs.140.00.UWPDesktop`.
Ships `AppxManifest.xml`, `AppxBlockMap.xml`, `AppxSignature.p7x`,
`resources.pri`, 40 store-tile PNGs, locales, and a full Chromium runtime
(`d3dcompiler_47.dll`, `dxcompiler.dll`, `ffmpeg.dll`, `vk_swiftshader.dll`,
`vulkan-1.dll`, `icudtl.dat`, `chrome_*.pak`).

Key file: `resources/app.asar` — **39,059,924 B**, 244 files, 3 unpacked.

### 2b. Debian package — `tradingview` 3.5.1-1

`Package: tradingview · Version: 3.5.1-1 · License: Proprietary ·
Architecture: amd64 · Installed-Size: 302373`. Installs to
`/opt/TradingView` plus an apt source list entry.

Key files: `resources/app.asar` — **21,280,234 B**, 177 files; unpacked native
modules `keytar.node`, `native/tvdbridge.node` (970,016 B),
`build/Release/classic_level.node`; and `resources/apparmor-profile`.

### 2c. Android — `1.20.87.2.1002610`

Base APK expanded to a directory (AndroidManifest.xml, 8 × `classes*.dex`,
`res/`, `assets/`, 111 `META-INF/*.version` package markers) plus
`split_config.arm64_v8a.apk` (57,871 B — only `libandroidx.graphics.path.so` and
`libdatastore_shared_counter.so`).

## 3. Findings that change the earlier verification

| Question | Answer from the artifact | Effect |
|---|---|---|
| Electron version of the Linux desktop app | **45.2.1, Chrome/156.0.8078.75**, app **3.5.1** (built 2026-11-17) | Corrects the "Electron 41" figure in `verification-2026-11-30.md`, which came from secondary sources |
| Is the Windows build also Electron? | **Yes** — same Chromium/Electron file layout, `app.asar` 39 MB | Confirms, again, that "raw .exe/.dll that need disassembly" was wrong |
| Which package is more inspectable? | **The MSIX, in this pair** — its asar carries `index.js.map` (**9,039,168 B**, a full source map). The deb's asar (21.3 MB) has **no map** and adds `app/new-tab/bundle.js` | **Flips my earlier conclusion.** For *this* build pair, Windows ships the friendlier artifact. Linux is not automatically better |
| Is the Android chart a WebView? | **No — it is native Compose.** 111 androidx markers include `ui-graphics`, `foundation`, `animation`, `material3`, `androidx.graphics_graphics-path`. The only web surface is `assets/{dark,light}/index.html`, which is a **reCAPTCHA** page (`Android.pushToken`, `Android.apiKey`) | **Confirms** the Kotlin/Compose half of your original claim; my "unverified" note was wrong |
| Does "Kotlin/Compose + WebView" mix hold? | Yes, but not for the chart: Compose UI + a small JS client (`assets/feature_chart_kotlin_js_client.js`, 371 KB, a bridge client, not a chart engine) | Nuance worth keeping |
| Is the Windows build sandboxed in an AppContainer? | **Largely no** — `runFullTrust` + `packageManagement`; it is a full-trust MSIX app | Softens the "Windows locks you out" line in my earlier note |

## 4. The finding that matters for the indicator project

**Neither package contains the indicator implementations.**

- Desktop: `configs/config.json` sets `defaultHost: https://www.tradingview.com/`
  and an `authHost`; the shell loads the live site. The 2.25 MB `index.js` and
  the `app/*.js` chunks are *shell* code (windows, tabs, keychain, updates,
  paywall/preload shims) — the chart and its studies are served by the website
  at runtime, exactly as the first claim said.
- Android: 81.5 MB of dex is real app code including chart UI, but no
  indicator maths is exposed as data; extracting any would mean decompiling dex
  and reading the result, then porting it — which is the redistribution problem
  this project already declined.
- The only JS that looks chart-adjacent on Android
  (`feature_chart_kotlin_js_client.js`, `pushstream_js_client.js`) is a
  **network/stream client**, not the study engine.

**Consequence:** CP-1…CP-3 cannot be fed from these packages. There is no
"copy the internals" step available here — not as a policy question, but because
the internals are not in the artifact. The published-mathematics + own-probe
route in `PLAN.md` is the only route the artifact leaves open.

## 5. What was deliberately not done

- No dex decompilation (`baksmali`/`jadx`), no asar extraction of JS into the
  repo, no copying of `index.js.map`, no logos/tiles, no CSS, no layout assets.
- No network replay: opening the app would talk to their servers; nothing here
  was executed.
- The 263 MB of parts and the 818 MB of extraction live in `/tmp` and are **not**
  in the git tree; `google_drive/` is ignored for future downloads.

## 6. If the owner wants more from this artifact

Pick one, and I will do it as a *findings-only* job:

1. **Version/defaults survey** — package names, versions, permissions, and
   platform differences, written up like this page (done).
2. **Android dex survey** — class-package inventory to establish *whether* study
   code is present at all, without quoting implementations.
3. **Nothing further** — keep the effort on published math and probes.

**Not verifiable here:** exact Electron version inside the MSIX (its asar
carries no version string; the deb's binary does), whether 7-Zip recovers the
zero-byte entries, and which studies the Android build computes locally.
