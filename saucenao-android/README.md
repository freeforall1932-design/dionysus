# SauceNAO Search — private Android starter

This is a clean, small native Android project scaffolded from the app flow indicated by the Google Drive `base.7z` APK archive: a home/image-picker screen and a result screen. The archive contains APK package contents, not a buildable Android source tree, so this project recreates the flow rather than importing opaque compiled code or bundled libraries.

## Privacy and dependency policy

- No ads, Google Mobile Ads, Firebase, analytics, crash reporting, attribution, push messaging, background workers, or third-party runtime dependencies.
- The only declared Android permission is `INTERNET`, needed for the user-requested SauceNAO lookup. No tracking or advertising ID permission is present.
- Image access uses Android's document picker. The app does not scan media or request broad storage access.
- Image bytes are sent to `https://saucenao.com/search.php` only after the user presses **Search SauceNAO**. Network processing is necessary for SauceNAO matching; do not submit sensitive images.
- API key is optional and saved in app-private preferences on-device. It is not sent anywhere except as the SauceNAO request parameter. Clear app storage to remove it.
- No image, query history, or results are persisted by the app. SauceNAO's own service-side handling is outside this app's control; check its current terms/privacy notice before use.
- HTTPS is enforced (`usesCleartextTraffic=false`). No app backup, avoiding backup of local settings.

## Build

Open `saucenao-android/` in Android Studio with JDK 17 and Android SDK platform 35 installed, or run:

```sh
gradle assembleDebug
```

The resulting APK is at `app/build/outputs/apk/debug/app-debug.apk`. The project intentionally pins a minimal direct dependency surface: Android Gradle Plugin and Kotlin plugin only; app code uses Android framework APIs.

## Archive review notes

Drive supplied `base.7z` (2.71 MB). It holds 735 APK entries, including compiled `classes.dex`, Android resources, ad-related markers (`play-services-ads*`, `admob_empty_layout`, ads identifier libraries), Firebase measurement/analytics markers, and Google service components. Those binaries are not carried into this source project. A real APK should still receive a full decompilation/manifest/component review before considering it trusted; archive entry names alone cannot prove what code executes. See `PRIVACY_REVIEW.md` for scope and follow-up checks.
