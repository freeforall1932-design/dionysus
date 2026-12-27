# Subtitle Studio — Android WebView shell (B15)

Minimal **Kotlin + WebView** wrapper around the existing web UI
(`prototype/`). Not a rewrite: same Subtitles / Video / Batch / Assistant.

## Why WebView first

| Path | Status |
|---|---|
| **This scaffold** | Fast shell; reuses all APIs and tests |
| ALAD-Mobile / live-translate patterns (MIT/Apache) | Later for MediaProjection + Gemini Live |
| Full native Compose UI | Only if WebView UX fails |

## Build (on your PC — needs Android Studio / SDK)

1. Open the `android/` folder in **Android Studio**.
2. Let Gradle sync (AGP 8.7, Kotlin 2.0, compileSdk 35). AGP 8.7 requires
   **Gradle 8.9+**; the wrapper is not committed, so either let Android Studio
   pick a matching version or run `gradle wrapper --gradle-version 8.9` once
   to pin it locally.
3. Run on emulator (API 26+) or device.

**Server URL**

| Where | URL |
|---|---|
| Emulator → PC | `http://10.0.2.2:8765` (default) |
| Real phone → PC LAN | `http://<PC-LAN-IP>:8765` — set via intent extra `url` or edit `strings.xml` |

Start the PC server first:

```bash
cd workbench/projects/foreign-dub-foundation/prototype
# A LAN bind (0.0.0.0) is refused without a token — generate one:
export FOREIGN_DUB_API_TOKEN="$(python3 -c 'import secrets; print(secrets.token_urlsafe(32))')"
python3 run_web.py --host 0.0.0.0 --port 8765
```

The first API call in the app asks for the token (a WebView prompt —
`WebChromeClient` is installed, so the prompt appears). Paste the same
`FOREIGN_DUB_API_TOKEN` value. The token lives in the WebView's session
storage for the session only.

Firewall: allow inbound TCP 8765 on the PC.

## Offline mock (no PC)

```bash
cd prototype
python3 build_standalone_html.py   # if present, or use DIST HTML from CI
cp DIST/subtitle-studio-offline.html android/app/src/main/assets/index.html
```

Then point `MainActivity` at `file:///android_asset/index.html` (see comments).

## Out of scope (later)

- MediaProjection system-audio capture (see ALAD-Mobile MIT)
- Gemini Live Translate sockets (needs M0 key + reconnect logic)
- Play Store packaging / signing (P-6)

## License

Same as the prototype (original project code).
