# How TradingView actually works — architecture from the artifacts

**Date:** 2026-11-30 · **Inputs:** the owner's `source.7z` (MSIX 3.5.1 + deb 3.5.1-1 +
Android 1.20.87.2.1002610), inspected in `/tmp` · **Method:** packaging metadata,
JSON configs it ships, preload surface, IPC channel names, hostnames and class-name
inventory. No code was copied into this repository and no decompiler was run.

This page answers "how does TV work" at the level that matters for building a
compatible indicator engine: **where the data comes from, where the numbers are
computed, and where the money is enforced.**

---

## 1. Three tiers, and none of them is a chart engine you can copy

| Tier | What it is | Evidence |
|---|---|---|
| **Website** `www.tradingview.com` | The product. Charts, studies, Pine, layouts, alerts | Shell config: `urls.defaultHost`, `chart: "chart/"`, `cookieName: "sessionid"`, `authHost: https://auth.tradingview.com` |
| **Desktop shell** (~2.25 MB `index.js` + `app/*` chunks) | A Chromium tab host: windows, tabs, menus, keychain, auto-update, crash reporting | 14 `app/` sub-apps (`new-tab`, `splash`, `menu`, `toast`, `tooltip`, `crash-view`, …), 6 preloads, `autoUpdater.*`, Sentry |
| **Android app** (~81 MB dex) | A *native* Compose app + protocol clients | 111 androidx markers (`compose.ui_ui-graphics`, `foundation`, `material3`), `okhttp3`, protobuf, `studylib.sdk` |

Desktop shells are thin; the Android app is fat. Both call the same backend.

## 2. Desktop shell anatomy

### Window policy (two very different webPreferences)

| Window kind | `nodeIntegration` | `contextIsolation` | `sandbox` | `webSecurity` | devTools |
|---|---|---|---|---|---|
| **Site windows** (`app/window`, `new-tab`) | `false` | `true` | `true` | `true` | only in debug mode |
| **Internal UI** (`splash`, `dialog`, `error`, `crash`) | `true` | `false` | — | — | follows debug mode |

So the site content is properly isolated; the shell's own chrome runs with Node and
its own preload. DevTools is gated behind `configs/config.json → advanced.debugMode`
(default `false`), and the splash window alone carries `showDevTools: true`.

### The bridge the site is given

`contextBridge.exposeInMainWorld` publishes exactly three globals — `TV`, `TVD`,
`__SENTRY_IPC__` — over 13 IPC channels:

```
tvd:get-audio          tvd:get-camera          tvd:get-credentials
tvd:get-screen         tvd:get-theme           tvd:get-theme-setting
tvd:get-watchlist      tvd:get-crosshair-sync  tvd:get-reports
tvd:set-credentials    tvd:log                 tvd:native-input-string
tvd:send-to-sentry-breadcrumb
```

That list *is* the feature delta between desktop and browser: microphones/cameras,
screen capture, the OS keychain (`keytar.node` + `native/tvdbridge.node`), the native
theme, watchlist sync between windows, crosshair sync across windows, and the
`tvd:hide-menu` handshake. Nothing study-related crosses the bridge — the shell
never touches numbers.

### Other shipped machinery

- `configs/nav-rules.json` (+ a JSON Schema): a declarative policy for every link —
  `${TV}/pricing/*` and `${TV}/black-friday/*` are forced **open-external**, dialogs
  and popups are routed (OAuth `will-create-window` → external), so the app cannot be
  navigated into a trap by a crafted link.
- Updater: `autoUpdater.checkForUpdates/downloadUpdate` against
  `tvd-packages.tradingview.com/stable/latest/win32/TradingView.appinstaller`.
- `advanced.concurrencyLimit: 2` — the shell admits only two windows loading at once;
  `windowLoadTimeout: 10000`, `infoRequestTimeout: 60000`.
- `apparmor-profile` in the deb; `runFullTrust` + `packageManagement` in the MSIX.

### Why the MSIX is the friendlier artifact

| | MSIX | DEB |
|---|---|---|
| Files in asar | 244 | 177 |
| JS | 7.4 MB | 6.5 MB |
| **Source maps** | **16.9 MB** | **0** |
| PNG | 7.8 MB | 7.8 MB |
| Media (webm/png/svg) | 5.6 MB | 5.6 MB |
| `.node` | 1.2 MB | 1.7 MB (adds `classic_level.node`) |

Same product, but the Windows package ships readable maps for every bundle.

## 3. The data plane (where candles come from)

Hostnames the client knows:

| Host | Role |
|---|---|
| `data.tradingview.com` | history / bar data |
| `mobile-data.tradingview.com` | mobile bar data |
| `pushstream.tradingview.com` | streaming quotes/bars (WS) |
| `quotes.tradingview.com` | quote snapshot |
| `symbol-search.tradingview.com` | symbol resolution |
| `scanner.tradingview.com` | screener |
| `charts-storage.tradingview.com` | saved layouts |
| `s3.tradingview.com` / `static.tradingview.com` | snapshots, static assets |
| `pricealerts`, `notifications`, `mobile-sp`, `info`, `economic-calendar` | the rest |
| `recaptcha.tradingview.com` | bot defence on auth |

The Android client ships `assets/pushstream_js_client.js` (46,455 B) plus a protobuf
runtime (`assets/feature_chart_kotlin_js_client.js`, 370,974 B) for the socket
protocol. **Consequence for us:** a compatible engine needs *bars*, not their feed —
any OHLCV source works, which is why `fixtures/` uses public Binance candles.

## 4. The study plane (where the numbers are — and are not)

**Desktop:** zero indicator content. Searching the whole asar for `Wilder`, `rma(`,
`Bollinger`, `Supertrend`, `Ichimoku`, `ta.rsi`, `TradingView.Chart` returns **0**
hits each. The word `pine` appears 228 times, and every hit is navigation (focus the
Pine editor, match `tradingview.com/pine-script-docs/…` URLs). The shell routes to
the site; the site computes.

**Android:** the only package that looks study-related is `studylib.sdk` — **62
classes, none of them an indicator.** They are the *bar and session* layer:

```
BarBuilder · IntradayBarBuilder (+ SessionBreak, ExtendedInterval, ShiftedInterval,
UnifiedShiftedBarCalculator, …) · MultidayBarBuilder (DailyBuilder, PeriodBuilder,
BusinessDaysBuilder, CalendarDaysBuilder) · SessionsSpec (+ Parser, Serializer,
Entry, HistoryEntry, SessionBorderParams, UnifiedEntryDecorator, …) · BusinessDay ·
BusinessDaysRange · ZonedDateTimesRange · SessionInfo · Time · TimeUtils ·
PlainExtrapolator
```

The lesson: TV treats **time-axis construction (sessions, calendars, extended
hours, business days, interval shifting, extrapolation) as its own engine**, separate
from studies. That is exactly the layer our `docs/conventions.md` flagged as
open questions (VWAP session boundary, gap handling) — and it is a *bar-layer*
concern, not an indicator concern.

Compose + `bdUI` (`com/tradingview/bdui`, 1,639 descriptors) render the chart; WebView
appears only for reCAPTCHA, legal pages and onboarding (`assets/{dark,light}/index.html`
is a reCAPTCHA form calling `Android.pushToken` / `Android.apiKey`).

## 5. The entitlement plane (why "unlock it locally" cannot work)

`assets/benefits.json` ships the plan matrix — limits are data the client reads from
the server, not logic it evaluates:

| Benefit | free | pro | pro_plus | pro_premium | pro_ultimate |
|---|---|---|---|---|---|
| `MULTIPLE_CHARTS` | 1 | 2 | 4 | 8 | 16 |
| `INDICATORS_ON_CHART` | **2** | 5 | 10 | 25 | 50 |
| `HISTORICAL_BARS` | 5,000 | 10,000 | 10,000 | 20,000 | 40,000 |

Also in the APK: 26 `paywall_*.webp` banners (`paywall_histogram`, `paywall_macd`,
`paywall_volume_profile`, …), plus `tvd:get-credentials` and the `sessionid` cookie.
Auth is `auth.tradingview.com`; entitlements are server assertions.

**Therefore:** patching the client can change what *your* UI draws; it cannot mint
bars your plan does not include, and it cannot invent study results the server has
not authorised. Free tier is capped at **2 indicators on a chart** — that is a server
number, and it is also why "which indicators are available" is a product question
before it is a maths question.

## 6. Version and build facts

| Artifact | Version | Notes |
|---|---|---|
| Desktop (both) | **3.5.1** | deb `3.5.1-1`; MSIX identity `3.5.1.8500`; files dated **2026-11-17** |
| Electron | **45.2.1** | Chromium **156.0.8078.75** (from the deb binary) |
| Android | **1.20.87.2.1002610** | 8 dex files, 81.5 MB; split APK ships only 2 tiny native libs |

## 7. What this changes in our plan

| Finding | Plan effect |
|---|---|
| No study engine in either desktop artifact | CP-1…CP-3 stay on published math + our probes; there is nothing to port |
| Bar/session building is its own TV layer | CP-5 gains a **`bars` module** before indicators: session spec, interval building, gap policy. VWAP reset and Ichimoku displacement become bar/render concerns with an explicit input |
| Entitlements are data, not code | The engine never gates; gating is a separate policy layer in CP-9, never inside `compute()` |
| Site windows are `sandbox: true`, `contextIsolation: true` | Any future UI we build should adopt the same defaults; no `nodeIntegration` in the renderer |
| Android chart is Compose, not WebView | Confirms the earlier claim and closes that question |
| MSIX ships full source maps | If a *convention* ever needs one private check, the MSIX is the artifact to read it in — findings only, still never committed |

## 8. Open questions this cannot answer

1. **Are desktop studies computed client-side?** The site's bundle is not in the
   artifact (it is fetched at runtime). The observation route is a normal browser
   session with DevTools — allowed as observation under `constraints.md` §2, not
   done here.
2. **What exactly is on the wire?** The protobuf schema for bars/quotes is not
   shipped; only clients that speak it are. Public exchange data sidesteps this.
3. **Where does Pine execute?** Nothing in these artifacts distinguishes
   server-side vs client-side evaluation.
4. **Does the Android build compute any study locally?** No indicator class names
   were found, but absence of names is not proof — it would take a dex survey that
   lists packages rather than quoting code.

**Not verifiable here:** items 1–4 above; the zero-byte sticker entries in the
archive (extractor codec gap).
