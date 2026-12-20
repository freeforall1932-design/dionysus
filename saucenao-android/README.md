# Reverse Image Search — experimental Android demo

A small native Android demo for searching one user-selected image with exactly one chosen service: SauceNAO, trace.moe, or AnimeTrace. Choose an image to prepare an on-device preview, select a provider, then tap **Search**. The app sends a bounded, resized JPEG directly to that provider only; there is no intermediary host and no automatic broadcast to the other services. Results are shown in the app, and a source page opens only when its link is tapped.

The provider set is deliberately limited to direct JSON/multipart APIs. IQDB is not included because the inspected integration relies on parsing its HTML form response rather than a documented JSON API. Google Lens can be used separately through the Android share sheet as described below; Lens results are not integrated into the app. Bing, Yandex, and the archived app's `rimg.us` upload service are out of scope. The archived APK reviewed in `PRIVACY_REVIEW.md` is a different multi-engine app; no archived binaries or libraries are imported.

## Google Lens and network options

Use **Share original image for Google Lens** after selecting an image, then choose Google Lens if it appears. This explicitly shares the original file (including any metadata), not the cropped or resized preview, with the app you select. Lens availability varies by device; alternatively open the Google app and select the image in Lens. Results remain in Google, and Google's policies apply. No image is sent to Lens automatically or combined with SauceNAO results.

### Built-in VPN using Proton WireGuard

This app embeds the [official WireGuard Android tunnel library](https://github.com/WireGuard/wireguard-android) (Apache-2.0) rather than Proton's full application. To use Proton: sign in **on Proton's website**, generate and download a [WireGuard configuration](https://protonvpn.com/support/wireguard-configurations), then in this app select **Choose Proton WireGuard configuration** and **Connect VPN**, and approve Android's VPN prompt. Tap **Disconnect VPN** to stop it. The free plan supports generating configurations, but a fixed configuration does not automatically update server selection or supply Proton's Smart Protocol, Stealth, or automatic reconnection. The app never asks for your Proton account password. Configuration contains a private key: keep the file private. It is held in app memory only, not saved by the app; select it again after the process exits.

**A started tunnel is not proof of a successful handshake, VPN exit location, or full-device coverage.** Configuration can route only part of traffic. Check your IP and routing independently before uploading. The app does not enforce fail-closed behavior, check the external Google Lens app, or automatically reconnect; Android always-on/lockdown is not implemented for the embedded tunnel. Traffic can use your normal connection when the tunnel drops or is stopped. Use a properly configured external VPN with Android lockdown instead if you require fail-closed behavior. DNS or VPN cannot guarantee unfiltered results. Proton's [official Android client](https://github.com/ProtonVPN/android-app) is GPL-3.0 and is not copied or bundled.

## Privacy and dependency policy

- No ads, analytics, crash reporting, attribution, monetization, or tracking. The optional embedded VPN uses the third-party WireGuard Android tunnel library.
- App searches use `INTERNET`. The WireGuard library declares an Android VPN service requiring system VPN consent. No advertising ID or broad storage permission is present.
- Images are selected through Android's document picker, decoded and resized in memory, and limited to 20 MiB of source data, an 1800-pixel working edge, and a 12 MiB prepared JPEG. A center-square crop is optional. Unsupported, unreadable, or oversized images are rejected.
- Selection and preview make no app search request. Sharing the original image is a separate explicit action. Only the single selected service receives the image after the explicit **Search** action. The request has timeouts, bounded response parsing, and a Cancel action; leaving the foreground also cancels an in-flight search. If upload had begun, the selected service may already have received the image.
- Optional API keys are supported for SauceNAO and trace.moe. A key is not saved to preferences or restored after activity recreation; it stays in memory and is sent only to the currently selected provider. AnimeTrace has no key field in this demo. No history, images, or search results are written to app storage. Clearing the image or leaving the activity releases the in-memory preview.
- The app's provider endpoints are fixed to `saucenao.com`, `api.trace.moe`, and `api.animetrace.com`; redirects are not followed. Result links are validated as HTTP/HTTPS and opened externally only when tapped. The app itself does not fetch result thumbnails or source pages. Review each provider's current terms/privacy notice before use; their service-side handling is outside this app's control.
- HTTPS is enforced for app traffic (`usesCleartextTraffic=false`), and app backup is disabled.

## Build and tests

Open `saucenao-android/` in Android Studio with JDK 17 and Android SDK platform 35 installed, or run:

```sh
gradle assembleDebug
gradle testDebugUnitTest
```

The resulting APK is at `app/build/outputs/apk/debug/app-debug.apk`. The app uses Android framework APIs and the WireGuard tunnel library; JUnit and Robolectric are test-only dependencies. Android 7.0 (API 24) or newer is required. Unit tests cover SauceNAO and alternative-provider response parsing, safe links, fixed endpoints, cancellation/idle-search gating, image-size/decode/crop/JPEG edge cases, and sample-size boundaries.

The `android-demo` GitHub Actions workflow runs the unit tests and debug APK build on app/workflow changes using JDK 17, Gradle 8.9, and Android SDK 35. It uploads a `reverse-image-search-debug-apk` artifact for seven days. The tests run with Robolectric (no emulator); device and network-monitor checks remain manual.

## Archive review notes

Static review of the 2.71 MB `base.7z` decoded its manifest/resources and inspected relevant DEX code. The archived app is `Image Search` (`com.thinkfree.searchbyimage`, version 8.0.3): it uploads locally selected images to `rimg.us` and opens Google Lens, Bing, and Yandex—not SauceNAO. The payload includes advertising/identifier and Firebase-related components. No APK was executed; runtime traffic, server-side retention, and deletion behavior were not verified. See `PRIVACY_REVIEW.md` for findings and scope.
