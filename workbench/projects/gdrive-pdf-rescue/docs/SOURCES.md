# Collected sources: what was read, what was kept, what was dropped

Eight references were collected for this project. All of them solve the same
problem (get a PDF out of a Google Drive preview that hides Download / Print /
Copy), and all of them share one algorithm: capture the viewer's page images and
assemble them into a PDF with jsPDF. They differ in how carefully they do it.

This page records what each one contributes, and — more usefully — which specific
defect in each was fixed here. The behaviour is reproduced from the source, not
from the READMEs.

## 1. GreasyFork #493184 — "Download protected PDF file from Google Drive" (v1.1)

```js
for (let img of document.getElementsByTagName("img")) {
  if (!/^blob:/.test(img.src)) continue;
  let imgData = imageToBase64(img);                 // canvas at natural size
  let [w, h] = rescale(pdfWidth, pdfHeight, img.naturalWidth, img.naturalHeight);
  pdf.addImage(imgData, "png", 0, 0, w, h);
  pdf.addPage();
}
pdf.deletePage(pdf.internal.getNumberOfPages());    // drop the trailing blank
```

**Kept:** the rescaled fit-to-page idea; the trailing-blank-page fix.
**Fixed:** PNG at quality 1.0 (enormous); `document`-wide image sweep (icons and
avatars included); one Letter page for every image regardless of the document's
page shape; a single `@require`d jsPDF from unpkg; no text layer; no page-count
check; fixed filename `download.pdf`.
**Note:** `GM_registerMenuCommand(..., "d")` uses a shortcut syntax that most
managers do not implement.

## 2. archieplaylist gist — "Download Protected View-Only Files from Google Drive (PDF)"

Adds a Trusted Types policy before injecting jsPDF from cdnjs, then walks
`getElementsByTagName("img")` and draws each blob image at `img.width`/`img.height`.

**Kept:** the observation that Google's pages enforce Trusted Types, so
`script.src = "https://…"` throws without a policy.
**Fixed:** the fix here is to **not inject a script at all** — jsPDF is bundled, so
there is no policy to appease. Also fixed: `img.width` is the *CSS* width (the
on-screen size), so this path captures roughly a 600 px image and the text in the
result is visibly soft; and `pdf.addPage()` is called after the last image too,
leaving a trailing blank page (the first source explicitly deletes it, this one
does not).

## 3. dpaluy gist — "Download view only protected PDF from Google Drive"

The most-copied version: load `jspdf.debug.js` from cdnjs, loop all images with a
`blob:` src, `canvas.toDataURL("image/jpeg", 1.0)`, `pdf.addImage(data, "JPEG", 0, 0)`.

**Kept:** JPEG instead of PNG is the right instinct for scanned pages.
**Fixed:** quality 1.0 and no size cap (~10 MB per A4 page); `drawImage(img, 0, 0)`
at the element's intrinsic-but-CSS-limited size; `addPage()` after every image
including the last; unhandled rejection when a page has not decoded yet; a
`debug` build of jsPDF in production.
**Useful signal:** the comments under this gist ask repeatedly "how do I get the
original resolution?" — that question is the reason this engine draws from the
decoded bitmap at `naturalWidth`/`naturalHeight` and reports the raster size it
actually achieved.

## 4. iamarghamallalick/… (mirrored as mhsohan/…) — "How to download protected view-only files from Google Drive"

The best of the console scripts. Instead of guessing which images are pages it
finds the page *placeholders*:

```js
const firstPage = images[0].parentElement;
const className = firstPage.className;      // e.g. "ndfHFb-c4YZDc-Wrql6b-page"
const pages = [...firstPage.parentElement.querySelectorAll(`:scope > .${className}`)];
```

and it waits for each page to load (`MutationObserver` + `scrollIntoView`) instead
of assuming everything is already rendered. It also uses the first image's natural
size for the PDF page format.

**Kept:** placeholder-driven page discovery (this engine generalises it into the
page plan, with page numbers where the viewer exposes them); the wait-for-load
idea (generalised into `seek()` and the capture retry loop).
**Fixed:** it throws when the page class name contains a space (real markup does);
it still misses pages the viewer has virtualised away, because it only visits
what is mounted; and it still uses jsPDF 1.3.2 from cdnjs.

## 5. YashIngole/GooglePDF-FETCHX

Trusted Types workaround + orientation detection:

```js
let orientation = img.width > img.height ? "landscape" : "portrait";
pdf = i === 0 ? new jsPDF(orientation) : pdf.addPage(orientation);
// then letterbox the image into the page
```

**Kept:** the landscape/portrait decision and the centred letterbox fit
(`fitRect()` in this engine does the same thing, in PDF points).
**Fixed:** a global orientation derived from one image is wrong for mixed
documents; the page is still a fixed Letter/A4 box, so an A5 or A4 document is
letterboxed with white margins instead of being reproduced at its own size — this
engine takes the page box from the viewer and uses a per-page size.

## 6. Rakantor/google-drive-pdf-downloader

The most engineered of the eight (TypeScript, esbuild, userscript + extension,
tests). Contributed the structural ideas this project kept:

- a **page-count check**: read the total from the viewer toolbar and refuse to save
  a partial file (`INCOMPLETE_CAPTURE`);
- **scroll-to-load-all** with settle detection, instead of "scroll manually first";
- **high-quality mode** that re-renders pages before capture;
- **text layer** extraction, so the output PDF is searchable;
- a **targets table** shared by the userscript header, the extension manifest and
  the runtime checks;
- an **abort/cancel** model across all phases;
- pure-JS testability of the core modules.

**Fixed or changed here:**

| Its behaviour | This engine |
|---|---|
| fetches its console bundle from a pinned GitHub release at run time | fully bundled; no network fetch, no pinned-URL drift |
| `@require`/CDN-free only for the extension; the userscript path still depends on an external bundle | every build is self-contained |
| screenshot-style capture that re-renders through zoom (`zoomSteps`/`ratio` heuristics) | capture uses the viewer's own raster at natural size; zoom only re-renders, never upscales |
| incomplete capture = hard failure only | hard failure by default, plus `pages`, `pageStride` and a degraded-page report for deliberately partial runs |
| desktop-first UI | 44 px targets, safe-area padding, bottom progress strip, panel capped to the viewport |
| no Android/1DM path | `GM_download` with a `blob:` URL, which 1DM routes to its own download dialog |
| extension needs a build step to be usable | `dist/extension` is a load-unpacked folder straight from the release build |

## 7. zavierferodova/Google-Drive-View-Only-PDF-Script-Downloader

A cleaned-up console script. Its distinctive choices: blob images must start with
`blob:https://drive.google.com/` (stricter than `/^blob:/`), per-image page
dimensions (`new jsPDF({ unit: "px", format: [w, h] })`), PNG with the `"SLOW"`
compression hint, and the filename taken from `meta[itemprop="name"]` with a
`.pdf` suffix added.

**Kept:** the filename logic (this engine extends it and sanitises the result);
per-page dimensions; the `"SLOW"` hint for PNG.
**Fixed:** `unit: "px"` makes a 1200 px-wide image a 1200 *point*-wide PDF page —
physically 42 cm wide; this engine sizes pages from the viewer's CSS page box and
maps the raster into it. PNG output stays available but is no longer the default.

## 8. Sources they reference

`zeltox/Google-Drive-PDF-Downloader` and the various gist forks repeat the same
`toDataURL("image/jpeg", 1.0)` + `addPage()` + Letter pattern; no distinct
mechanism was found in them beyond what is listed above.

---

## Summary of the merge

| Concern | Sources | This project |
|---|---|---|
| Finding pages | 1,2,3,5,7: every `blob:` image; 4,6: page placeholders | page plan + page identity + placeholder and raster merge (`scanner.ts`, `planner.ts`) |
| Virtualised pages | none | sweep + per-page seek (`scroller.ts`) |
| Completeness | none (`4`,`6` partially) | toolbar total check → `INCOMPLETE_CAPTURE` |
| Resolution | CSS size in 1-5,7; natural size in 6 | natural raster size, capped (`capturer.ts`) |
| Compression | PNG q=1 or JPEG q=1 | JPEG 0.85 default, exposed (`panel.ts`) |
| Page geometry | Letter/A4 fixed, or px-as-points | viewer page box, rotation-aware (`pixels.ts`) |
| Text | none | invisible text layer + fidelity metric (`text-layer.ts`) |
| Library loading | `@require`/cdnjs/unpkg at run time | bundled (`build/build.mjs`) |
| Trusted Types | per-script workaround | not needed: no injected script |
| Mobile | none | 1DM build + `GM_download` (`platform.ts`) |
| Native export | none | preflight probe of Drive's export link (`preflight.ts`) |
