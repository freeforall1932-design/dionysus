# Base archive and privacy review

## Source artifact

- Google Drive file: `base.7z` (`application/x-7z-compressed`, 2,707,754 bytes).
- The archive is a compiled APK package payload under `base/`, not source code. It contains 735 entries, including `classes.dex` and a binary `AndroidManifest.xml`.
- Resource layout names suggest home/result screens (`activity_main`, `fragment_home`, `fragment_result`) and an image chooser. These are treated as flow clues only; the original implementation was not copied.
- Entry names include `play-services-ads*`, `admob_empty_layout`, `play-services-ads-identifier`, Firebase analytics/measurement and Firebase installations/component metadata. Presence is not by itself proof of data collection, but it warrants excluding the original compiled payload rather than assuming it is clean.

## New source audit baseline

- Manifest declares only `android.permission.INTERNET`; no advertising ID, location, contacts, camera, storage, or notification permission.
- No service, receiver, provider, scheduled job, analytics SDK, ad SDK, or crash SDK declared.
- No INTERNET call occurs until the user presses the search button; only selected image bytes and optional SauceNAO API key go to the documented SauceNAO search endpoint.
- API key stored only in app-private SharedPreferences. No local search history/cache.
- `allowBackup=false`, HTTPS-only, no broad media/storage permission.

## Before distributing an APK

1. Build and inspect the merged manifest and final dependency graph; verify no transitive analytics or ad packages enter the app.
2. Inspect the final APK with Android Studio APK Analyzer/apktool and run a static scanner such as MobSF. Review every manifest component and outbound domain.
3. Test with a network monitor to confirm idle launch is network-silent and a search contacts only SauceNAO (plus Android system endpoints outside app control).
4. Verify SauceNAO API usage, rate limits, and its current privacy/retention terms. This app cannot control server-side handling after upload.
5. Add response parsing and URL handling tests, and test large/unsupported image cases before release.
