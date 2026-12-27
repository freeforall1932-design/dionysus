# Reverse Image Search — experimental Android demo

A small native Android demo for searching one user-selected image with exactly one chosen service: SauceNAO, trace.moe, or AnimeTrace. Choose an image to prepare an on-device preview, select a provider, then tap **Search**. The app sends a bounded, resized JPEG directly to that provider only; there is no intermediary host and no automatic broadcast to the other services. Results are shown in the app, and a source page opens only when its link is tapped.

The provider set is deliberately limited to direct JSON/multipart APIs. IQDB is not included because the inspected integration relies on parsing its HTML form response rather than a documented JSON API. Google Lens is available through a separate direct upload button and an optional Android share sheet, as described below. Bing, Yandex, and the archived app's `rimg.us` upload service are out of scope. The archived APK reviewed in `PRIVACY_REVIEW.md` is a different multi-engine app; no archived binaries or libraries are imported.

## Google Lens and network options

Tap **Google SafeSearch settings** to open Google’s settings in the app’s WebView, including from the Lens results screen. Google decides whether the setting can be changed, and the WebView session may differ from your regular browser.

Tap **Search Google Lens** to upload the resized JPEG preview (including any crop) directly to `lens.google.com` and open Google's results page in the app. This does not send the image to SauceNAO or an intermediate image host. SauceNAO can be searched separately with its own button; Google results remain Google's page and are not merged with SauceNAO matches. The Lens upload uses an undocumented web flow, informed by [ShareToLens](https://github.com/Nulifyer/ShareToLens), and may break or be blocked by Google. No live compatibility has been verified. Google receives the image and its normal privacy policy applies. The embedded page uses JavaScript, Google cookies and web storage, and can load other web resources; tapped non-Google links open in an external browser. Google or these sites may receive network metadata. WebView data may persist in app storage until the user clears app data.

As a fallback, **Share original image for Google Lens** uses the Android share sheet. It shares the original file (including metadata), not the cropped or resized preview, with the app chosen. Lens availability varies by device and results open in that app.

### Built-in VPN using Proton WireGuard

This app embeds the [official WireGuard Android tunnel library](https://github.com/WireGuard/wireguard-android) (Apache-2.0) rather than Proton's full application. To use Proton: sign in **on Proton's website**, generate and download a [WireGuard configuration](https://protonvpn.com/support/wireguard-configurations), then in this app select **Choose Proton WireGuard configuration** and **Connect VPN**, and approve Android's VPN prompt. Tap **Disconnect VPN** to stop it. The free plan supports generating configurations, but a fixed configuration does not automatically update server selection or supply Proton's Smart Protocol, Stealth, or automatic reconnection. The app never asks for your Proton account password. Configuration contains a private key: keep the file private. It is held in app memory only, not saved by the app; select it again after the process exits.

The optional **Require this app’s VPN tunnel** checkbox prevents starting the app’s searches while the embedded tunnel is down and attempts to cancel an in-flight upload on a reported disconnect. It is only a best-effort check, not a kill switch; it cannot guarantee routing or cover the external Lens share option. VPN state changes refresh the screen while it is visible.

**A started tunnel is not proof of a successful handshake, VPN exit location, or full-device coverage.** Configuration can route only part of traffic. Check your IP and routing independently before uploading. The app does not enforce fail-closed behavior, check the external Google Lens app, or automatically reconnect; Android always-on/lockdown is not implemented for the embedded tunnel. Traffic can use your normal connection when the tunnel drops or is stopped. Use a properly configured external VPN with Android lockdown instead if you require fail-closed behavior. DNS or VPN cannot guarantee unfiltered results. Proton's [official Android client](https://github.com/ProtonVPN/android-app) is GPL-3.0 and is not copied or bundled.

## Privacy and dependency policy

- No ads, analytics, crash reporting, attribution, monetization, or tracking. The optional embedded VPN uses the third-party WireGuard Android tunnel library.
- App searches use `INTERNET`. The WireGuard library declares an Android VPN service requiring system VPN consent. No advertising ID or broad storage permission is present.
- Images are selected through Android's document picker, decoded and resized in memory, and limited to 20 MiB of source data, an 1800-pixel working edge, and a 12 MiB prepared JPEG. A center-square crop is optional. Unsupported, unreadable, or oversized images are rejected.
- Selection and preview make no app search request. Sharing the original image is a separate explicit action. Only the single selected service receives the image after the explicit **Search** action. The request has timeouts, bounded response parsing, and a Cancel action; leaving the foreground also cancels an in-flight search. If upload had begun, the selected service may already have received the image.
- Optional API keys are supported for SauceNAO and trace.moe. A key is not saved to preferences or restored after activity recreation; it stays in memory and is sent only to the currently selected provider. AnimeTrace has no key field in this demo. The app does not save search history, images, or API results itself; Google’s embedded WebView may persist cookies and web storage. Clearing the image or leaving the activity releases the in-memory preview.
- The JSON-provider endpoints are fixed to `saucenao.com`, `api.trace.moe`, and `api.animetrace.com`; redirects are not followed. Result links are validated as HTTP/HTTPS and opened externally only when tapped. The JSON results do not fetch thumbnails or source pages; the Google results WebView can fetch page resources. Review each provider's current terms/privacy notice before use; their service-side handling is outside this app's control.
- HTTPS is enforced for app traffic (`usesCleartextTraffic=false`), and app backup is disabled.

## Build and tests

Open `saucenao-android/` in Android Studio with JDK 17 and Android SDK platform 35 installed, or run:

```sh
gradle assembleDebug
gradle testDebugUnitTest
```

AGP 8.7.3 requires **Gradle 8.9+** (CI installs exactly that version); the
wrapper is not committed, so pin it locally with
`gradle wrapper --gradle-version 8.9` if your system Gradle is older.

The resulting APK is at `app/build/outputs/apk/debug/app-debug.apk`. The app uses Android framework APIs and the WireGuard tunnel library; JUnit and Robolectric are test-only dependencies. Android 7.0 (API 24) or newer is required. Unit tests cover SauceNAO and alternative-provider response parsing, safe links, fixed endpoints, cancellation/idle-search gating, image-size/decode/crop/JPEG edge cases, and sample-size boundaries.

The `android-demo` GitHub Actions workflow runs the unit tests and debug APK build on app/workflow changes using JDK 17, Gradle 8.9, and Android SDK 35. It verifies the APK signature and uploads a `reverse-image-search-debug-apk` artifact for seven days. The APK is signed with an automatically generated **debug** key and is suitable for testing, not release. CI keys can differ between runs; Android may require uninstalling a previous build signed with a different key, which deletes its app data. A stable release-signing key is not configured. The tests run with Robolectric (no emulator); device and network-monitor checks remain manual.

## Archive review notes

Static review of the 2.71 MB `base.7z` decoded its manifest/resources and inspected relevant DEX code. The archived app is `Image Search` (`com.thinkfree.searchbyimage`, version 8.0.3): it uploads locally selected images to `rimg.us` and opens Google Lens, Bing, and Yandex—not SauceNAO. The payload includes advertising/identifier and Firebase-related components. No APK was executed; runtime traffic, server-side retention, and deletion behavior were not verified. See `PRIVACY_REVIEW.md` for findings and scope.
