# Base archive and privacy review

## Source artifact and review scope

- Google Drive file: `base.7z` (`application/x-7z-compressed`, 2,707,754 bytes); SHA-256 `0576fa973c37be527b71b2da2398837e9a834943441e9e854b4e106a3dea19fd`.
- Safe extraction found 776 archive entries, including 41 directories and 735 regular files, with 8,491,488 bytes uncompressed. The `base/` payload is compiled APK package data, not source code.
- Decoded manifest identity: package `com.thinkfree.searchbyimage`, label `Image Search`, version `8.0.3` (version code 50), min SDK 21, target SDK 33. The launcher activity also accepts `ACTION_SEND` with `image/*`.
- The manifest includes `INTERNET`, `ACCESS_NETWORK_STATE`, `WAKE_LOCK`, `FOREGROUND_SERVICE`, legacy `READ_EXTERNAL_STORAGE` and `WRITE_EXTERNAL_STORAGE` (the latter capped at API 28), `com.google.android.gms.permission.AD_ID`, and the Play install-referrer permission. The application sets `allowBackup=true` and declares Google Ads, Firebase/measurement, and WorkManager components.
- Review performed on 2026-12-13: decoded binary XML/resources and inspected relevant DEX strings/instructions. The APK was not executed, and no dynamic traffic, complete source decompilation, signature provenance, or server-side retention behavior was verified. Treat these as static indicators, not proof of runtime behavior.

## Reconstructed archived workflow

1. The home screen offers **Select From Gallery**, **Take a Photo**, and **Get From Web**; a shared image can also be received from another app. The UI supports preview and crop/edit.
2. For a locally selected image, the app decodes it and sends a JPEG (quality 75) in a multipart `image` field to `https://rimg.us/app/api/op/fetch.php` as part of preparing the image—before the user taps **Search**. The multipart filename is built as `aw<ANDROID_ID>_<timestamp>.jpg`.
3. The app expects JSON fields `imageUrl` and `fileName`, loads the returned image URL for preview, and keeps the file name as a removal ID. It contains a second endpoint, `https://rimg.us/app/api/op/remove.php`, which accepts `remove_id` and is called when replacing/clearing a previous image. This is evidence of a deletion request, not proof that the server deletes it or how long it retains uploads.
4. Tapping **Search** passes the image URL to a result activity with **Bing**, **Yandex**, and **Google** tabs. Each tab builds a provider URL (including Bing Images, Yandex Images, and Google Lens) and displays it in a WebView. The app is therefore a multi-engine reverse-image-search front end, not a SauceNAO client. No SauceNAO endpoint or reference was found in the inspected DEX.

## Archive privacy/security signals

- Local-image bytes leave the device as soon as the app prepares the selected image, not only after an explicit search action. The app's own hosting endpoint is `rimg.us`; its returned URL is then used by third-party search providers. The server's access controls and retention cannot be established from the APK.
- The upload filename embeds `ANDROID_ID` and a timestamp. Separately, startup code reads `ANDROID_ID`, increments a local launch counter, and constructs a payload containing that ID, app version `1.1.8`, launch count, and OS version. In the inspected DEX, the associated runnable passes an empty string to `URL(...)`, so this apparent startup POST has no valid destination in this build; it was not runtime-tested. The embedded app version also differs from the manifest version `8.0.3`.
- Advertising signals are concrete: the manifest has the advertising-ID permission, the main layout contains a Google Mobile Ads banner, and `MainActivity` initializes/loads Mobile Ads. Firebase Analytics/Measurement and Crashlytics-related code/configuration, plus install-referrer components, are also present. Their inclusion indicates third-party SDK capability; it does not by itself establish the exact events, identifiers, or data that reached a server.
- `allowBackup=true`, legacy storage permissions, WorkManager components, and the exposed image-sharing activity are additional review points. The declared components and permissions do not alone prove background work or broad storage access is exercised.

## Earlier multi-provider demo implementation

This section describes the demo at the time of the archive review and predates the embedded WireGuard service and Google Lens WebView. See README.md for the current behavior and privacy disclosures.

- Manifest declares only `android.permission.INTERNET`; no advertising ID, location, contacts, camera, broad storage, or notification permission. It declares no service, receiver, provider, scheduled job, analytics SDK, ad SDK, or crash SDK. `allowBackup=false` and cleartext traffic is disabled.
- The screen and image preview are local-only. One radio-selected provider receives the image only after the explicit **Search [provider]** action: SauceNAO (`https://saucenao.com/search.php`), trace.moe (`https://api.trace.moe/search?anilistInfo`), or AnimeTrace (`https://api.animetrace.com/v1/search`). No request is sent to unselected providers. The app does not route uploads through `rimg.us`, Lens/Bing/Yandex, or another intermediary. Redirects are disabled.
- Image input is bounded to 20 MiB before decoding, downsampled to an 1800-pixel maximum edge, and JPEG output is capped at 12 MiB. An optional in-memory center-square crop is available. The preview, upload bytes, and result list are kept in memory only; the selected document URI may be included in transient activity saved state for recreation, but no image file or search history is written by the app.
- Optional API keys for SauceNAO and trace.moe are not stored in preferences, are excluded from view-state saving/autofill where supported, and are cleared when switching providers or destroying the activity. The SauceNAO key is sent in its multipart request; a trace.moe key, if provided, is sent in its `x-trace-key` header. AnimeTrace has no key field in this implementation.
- Connect/read timeouts, bounded JSON response reads, explicit cancellation that disconnects the request (including when the activity leaves the foreground), rate-limit/auth/error messages, quota display where supplied, ten-result caps, safe HTTP/HTTPS URL validation, and user-tapped external links are implemented. IQDB is intentionally not included: the inspected integration submits a form and parses HTML rather than using a documented JSON API, so it needs separate stability/terms review before adoption.
- Focused JUnit/Robolectric tests cover SauceNAO, trace.moe, and AnimeTrace response parsing, quotas/link handling, fixed endpoints, idle/provider-selection gating, cancellation, and image-source size/decode/crop/JPEG cases. The root `android-demo` GitHub Actions workflow runs these tests and builds the debug APK with JDK 17, Gradle 8.9, and Android SDK 35; the latest checked run passed. The local sandbox lacks Java/Gradle/Android SDK, so no local build/test was run. CI uses Robolectric rather than an emulator; no device test or network-monitor capture has been performed. Static inspection confirms there is no request invocation in `onCreate`; runtime network-silence and live endpoint verification remain outstanding.

## Before distributing an APK

1. Build and inspect the merged manifest and final dependency graph; verify no transitive analytics or ad packages enter the app.
2. Inspect the final APK with Android Studio APK Analyzer/apktool and run a static scanner such as MobSF. Review every manifest component and outbound domain.
3. Run the added unit tests, then test with a network monitor to confirm idle launch is network-silent and a search contacts only the selected provider (plus Android system endpoints outside app control).
4. Verify the current API usage, rate limits, terms, and privacy/retention policies of SauceNAO, trace.moe, and AnimeTrace. This app cannot control service-side handling after upload.
5. Test the cancel/timeout flow and image selection on a current device, including content providers that report unknown MIME type or size.
