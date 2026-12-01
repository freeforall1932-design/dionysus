# Verification — the "Windows msix vs Linux deb" claim

**Date:** 2026-11-30 · **Verdict: substantially true, with corrections.**

> **Correction (same day, after the owner supplied the packages):** three points
> below are now settled against the real artifacts — see
> [`artifact-inspection-2026-11-30.md`](artifact-inspection-2026-11-30.md).
> (a) the desktop app is **Electron 45.2.1 / Chrome 156**, not 41; (b) the
> Windows MSIX is the **more** inspectable package in this pair (it ships a
> 9.0 MB source map; the deb does not); (c) the Android chart **is** native
> Compose, so the Kotlin/Compose half of the original claim was right.
> The decisive point — server-side data and entitlements — stands unchanged.

## What was checked

| Claim | Result |
|---|---|
| TradingView Desktop is Electron (Chromium + Node.js) | **True** — **Electron 45.2.1 / Chrome 156.0.8078.75**, app 3.5.1, built 2026-11-17 (read from the Linux binary); the Linux package ships the full Electron layout: `chrome-sandbox`, `chrome_*.pak`, `icudtl.dat`, `libEGL.so`, `libffmpeg.so`, `resources.pak`, `locales/*.pak`, `v8_context_snapshot.bin`, `snapshot_blob.bin`. |
| Linux `.deb` exposes a readable app bundle | **True** — but with a correction: the deb's `app.asar` is **21.3 MB with no source map**, while the **MSIX's is 39.1 MB including a 9.0 MB `index.js.map`**. For this pair, Windows is the more readable artifact. |
| Windows artifact is an `.msix` | **True** — `TradingView.msix`, ~160 MB, installed via `Add-AppxPackage`; needs `Microsoft.VCLibs.x64.14.00.Desktop`; x64 only, no ARM. |
| Windows build ships "raw .exe / .dll" that need low-level disassembly | **Mostly false** — the `.msix` is also Electron. It contains packaged app code, not hand-written native logic. `tvdbridge.node` is the native piece on both platforms. The real difference is packaging (MSIX container + Windows Store sandbox) vs. a plain `.deb` directory tree. |
| Windows gives "unrestricted filesystem access" | **Wrong in both directions.** The MSIX declares `runFullTrust` + `packageManagement`, not an AppContainer, and its asar carries a **9.0 MB source map** the deb lacks — so for this build pair the **Windows package is the more inspectable one**. Windows still wins on environment control; "Linux is more inspectable" does not hold here. |
| Android APK is Kotlin/Compose "natively" | **Confirmed** — 111 androidx markers include `compose.ui_ui-graphics`, `foundation`, `animation`, `material3`; the only HTML surface is a reCAPTCHA page, not a chart. |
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

**Still not verified:** the exact Electron version *inside the MSIX* (its asar
carries no version string; the deb's binary does); whether the MSIX is
self-contained enough to render anything offline (its config points every
window at `https://www.tradingview.com/`); and whether any study maths ships on
the Android side.
