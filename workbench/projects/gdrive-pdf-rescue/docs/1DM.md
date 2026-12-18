# 1DM Browser (Android) notes

The 1DM build is `dist/gdrive-pdf-rescue.1dm.user.js`. It is byte-for-byte the same
engine as the desktop userscript; the differences are the metadata block
(`@compatible 1DM-Browser-Android`), the save transport and the on-screen advice.

## Why a separate build exists

On a desktop browser, the console build and every userscript can finish with

```js
const a = document.createElement("a");
a.href = URL.createObjectURL(blob);
a.download = name;
a.click();
```

Inside 1DM Browser on Android that click is frequently swallowed by the WebView:
the page creates a blob URL, the anchor click does not reach Android's download
manager, and nothing happens. 1DM's own userscript reference documents the route
that does work:

> `GM_download`: URL strings only; no Blob/File inputs. A `data:` or `blob:` link
> of the page always opens the browser's download dialog with the given name.
> In website previews these links fail.

So the 1DM build hands `GM_download` **a `blob:` URL string and a filename**, and
1DM opens its own download dialog for it. That is the whole trick, and it is
implemented in `src/core/output.ts` (`preferNativeDownload`) with the capability
check in `src/platform.ts`.

Two consequences that are handled explicitly:

1. **No double save.** `GM_download`'s `onload` means *the transfer started or the
   dialog accepted* — not that a file was written. The engine therefore does not
   also fire an anchor click (that would save twice). The blob URL is kept alive
   for two minutes so a slow Android transfer can still read it.
2. **No `@require`.** 1DM downloads `@require`/`@resource` files once at install and
   serves them from its own store — but a failed or missing fetch leaves the script
   broken. jsPDF is bundled instead, so install is a single file with no network
   dependency afterwards.

## Install

1. **Userscripts** in 1DM (main menu) or **⋮** in 1DM Browser.
2. First run: read the disclaimer and agree.
3. **+** → one of:
   - **Install from clipboard** — copy the contents of `dist/gdrive-pdf-rescue.1dm.user.js`;
   - **Install from url** — paste a raw URL ending in `.user.js`;
   - **Install from file** — pick the file (10 MB script limit; this build is ~460 KB).
4. Review the permission sheet: it should ask for `GM_download`,
   `GM_registerMenuCommand`, `GM_getValue`, `GM_setValue`.
5. **Save**, then reload the Google page.

## Permissions worth enabling in 1DM

| 1DM setting | Why |
|---|---|
| *Allow download without confirmation* | skips 1DM's download editor for the blob save; `saveAs: true` still opens it |
| *Show Toast Message when Downloading* | a visible confirmation that the transfer was accepted |

## Using it

1. Open the document in 1DM Browser and let page 1 render.
2. Tap **Download PDF** (bottom-right) → **Start rescue**.
3. Keep the tab in the foreground. Android suspends background tabs, and the blob
   belongs to this page while it saves. For a long document, leave the screen on.
4. Accept the download in 1DM. The file lands in the usual 1DM/Downloads location.

The Userscripts menu also has **Rescue PDF: start now**, which uses the saved
settings without opening the panel.

## Limits on Android

- **Memory.** Each page is encoded and released before the next, and the raster is
  capped at 4000 px on the long edge. A 300-page document is still a long run; use
  *Every Nth page* to test.
- **Background tabs.** There is no fix in a userscript. Keep the tab foreground.
- **Frames.** The build is `@noframes`. Drive renders the viewer in the top document;
  if a future layout moves it into an iframe, the script will not follow it in.
- **Android version.** 1DM 20.x targets Android 7+; userscripts in frames need a
  recent Android System WebView.
- **Previews.** 1DM runs matching scripts in website previews, but a `blob:` save
  fails in a preview. Open the document in the full 1DM Browser tab.

## If the button does not appear

1. Userscripts menu → is the script **enabled** for `drive.google.com`?
2. Menu → **Rescue PDF: check what this viewer allows**; the info is printed to the
   console. `renderedPages: 0` means the viewer has not rendered yet — scroll a bit.
3. Pull to refresh the page and wait for page 1 to draw before tapping the button.
