# Verification — the "Windows msix vs Linux deb" claim

**Date:** 2026-11-30 · **Verdict: substantially true, with one correction and one
important caveat.**

## What was checked

| Claim | Result |
|---|---|
| TradingView Desktop is Electron (Chromium + Node.js) | **True** — Electron 41 since app 3.4.x; the Linux package ships the full Electron layout: `chrome-sandbox`, `chrome_*.pak`, `icudtl.dat`, `libEGL.so`, `libffmpeg.so`, `resources.pak`, `locales/*.pak`, `v8_context_snapshot.bin`, `snapshot_blob.bin`. |
| Linux `.deb` exposes a readable app bundle | **True** — `resources/app.asar` plus `app.asar.unpacked/` with two native modules: `keytar.node` and `native/tvdbridge.node`. That is an ordinary asar archive, readable with any asar tool. |
| Windows artifact is an `.msix` | **True** — `TradingView.msix`, ~160 MB, installed via `Add-AppxPackage`; needs `Microsoft.VCLibs.x64.14.00.Desktop`; x64 only, no ARM. |
| Windows build ships "raw .exe / .dll" that need low-level disassembly | **Mostly false** — the `.msix` is also Electron. It contains packaged app code, not hand-written native logic. `tvdbridge.node` is the native piece on both platforms. The real difference is packaging (MSIX container + Windows Store sandbox) vs. a plain `.deb` directory tree. |
| Windows gives "unrestricted filesystem access" | **Corrected** — the MSIX runs in an AppContainer with a virtualized install path (`WindowsApps`). The Linux `.deb` installs to ordinary directories with normal POSIX permissions, so **Linux is the more inspectable target**, not Windows. Windows wins on *environment control* (native debugger, VPS/VM flexibility); Linux wins on *static inspection*. |
| Android APK is Kotlin/Compose "natively" | **Not verified** — TradingView's Android chart is not a documented Kotlin/Compose chart; the charting surface has historically been web-rendered inside a WebView with native chrome around it. Treat the "native vs web" split as unconfirmed. |
| Offline use is blocked because market data and entitlements are server-side | **True, and it is the decisive point.** The desktop app is a shell that loads `tradingview.com`; charts, Pine, account and plan all come from the server at runtime. |
| Paid features can be unlocked offline by local modification | **False.** Plan entitlements are evaluated server-side and the feed is remote. Local edits can change your own UI chrome; they cannot mint data or entitlements. Attempting it is a licence/ToS violation and is out of scope for this repository (see `docs/constraints.md`). |

## The practical consequence for this project

If the goal is *a local engine that reproduces indicator numbers*, the operating
system of the desktop app is irrelevant — the numbers do not live in the client.
They live in formulas. That is why the engine here is built from published
mathematics plus our own probes and public candles, and why it runs anywhere Node
runs. Choosing Windows over Linux buys you a comfier debugger; it buys you zero
indicator fidelity.

## Sources

- TradingView Desktop release notes (Electron version per app release).
- TradingView Linux install documentation (deb/snap install, keyring).
- FreeBSD `finance/linux-tradingview` package file list (the Electron file layout
  and `resources/app.asar` + `app.asar.unpacked/{keytar,tvdbridge}.node`).
- Public write-ups of the MSIX installer path (`Add-AppxPackage`, VCLibs, x64-only).

**Not verified here:** the Android APK's internal architecture (no APK on hand and
no public authoritative description); the exact Electron version of the *Windows*
build on this date; whether TradingView's own desktop shell ships
`OnlyLoadAppFromAsar` enabled. All three are checkable the moment an artifact is
provided.
