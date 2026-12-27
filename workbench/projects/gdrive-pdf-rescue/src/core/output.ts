/**
 * File output with three transports, chosen by capability (never by UA sniffing
 * alone) and degrading in this order:
 *
 *  1. `native-download` — the userscript manager's GM_download with a blob: URL.
 *     On 1DM this is the only reliable path on Android: a blob: link opens the
 *     browser's download dialog, which survives the WebView, whereas a
 *     page-created <a download> click can be silently swallowed. 1DM's own
 *     reference notes GM_download takes URL strings only (never a Blob), and that
 *     blob:/data: links bypass the manager's own transfer editor.
 *  2. `anchor-download` — a regular <a download href=blob:> click. Works in every
 *     desktop browser and in console mode.
 *  3. `none` — the caller keeps the bytes open in a tab as a last resort.
 *
 * Image pages (output: "images") use the same transports one page at a time.
 */

import { nativeDownload } from "../platform";

export type Transport = "native-download" | "anchor-download" | "none";

export interface SaveOptions {
  filename: string;
  mime: string;
  preferNative?: boolean;
  saveAs?: boolean;
  signal?: AbortSignal;
}

export interface SaveOutcome {
  transport: Transport;
  bytes: number;
}

const MIME = {
  pdf: "application/pdf",
  jpeg: "image/jpeg",
  png: "image/png",
} as const;

export function mimeFor(kind: "pdf" | "jpeg" | "png"): string {
  return MIME[kind];
}

function clickAnchor(url: string, filename: string): boolean {
  try {
    const anchor = document.createElement("a");
    anchor.href = url;
    anchor.download = filename;
    anchor.rel = "noopener";
    anchor.style.display = "none";
    (document.body || document.documentElement).appendChild(anchor);
    anchor.click();
    setTimeout(() => anchor.remove(), 4000);
    return true;
  } catch {
    return false;
  }
}

function revokeLater(url: string, delay = 120_000): void {
  // A short delay is enough for the browser to start the transfer; a long one
  // keeps the blob alive for slow Android downloads.
  setTimeout(() => {
    try {
      URL.revokeObjectURL(url);
    } catch {
      /* already gone */
    }
  }, delay);
}

/**
 * Save bytes locally.
 *
 * `saveAs` is only meaningful on the native path (a save dialog); the anchor
 * path always writes to the default download folder.
 */
export async function saveBytes(bytes: Uint8Array, options: SaveOptions): Promise<SaveOutcome> {
  if (options.signal?.aborted) throw new DOMException("Aborted", "AbortError");
  const blob = new Blob([bytes as unknown as BlobPart], { type: options.mime });
  const url = URL.createObjectURL(blob);

  if (options.preferNative) {
    let fallbackStarted = false;
    const fallback = () => {
      if (fallbackStarted) return;
      fallbackStarted = true;
      // The native manager may report an error after accepting the request.
      // Use a fresh blob URL so even a late error can still fall back.
      const fallbackUrl = URL.createObjectURL(new Blob([bytes as unknown as BlobPart], { type: options.mime }));
      if (clickAnchor(fallbackUrl, options.filename)) revokeLater(fallbackUrl);
      else {
        try {
          window.open(fallbackUrl, "_blank", "noopener");
        } catch {
          /* the original native attempt remains the only option */
        }
      }
    };
    const result = nativeDownload(url, options.filename, Boolean(options.saveAs), fallback);
    if (result.ok && result.started) {
      // Do not fire the anchor on success: that would save twice. The error
      // callback above is the fallback for a later native failure.
      revokeLater(url);
      return { transport: "native-download", bytes: bytes.byteLength };
    }
    if (fallbackStarted) return { transport: "anchor-download", bytes: bytes.byteLength };
  }

  if (clickAnchor(url, options.filename)) {
    revokeLater(url);
    return { transport: "anchor-download", bytes: bytes.byteLength };
  }

  revokeLater(url, 1000);
  return { transport: "none", bytes: bytes.byteLength };
}

/** Open bytes in a new tab (fallback when no download transport worked). */
export function openBytes(bytes: Uint8Array, mime: string): boolean {
  try {
    const blob = new Blob([bytes as unknown as BlobPart], { type: mime });
    const url = URL.createObjectURL(blob);
    const opened = window.open(url, "_blank", "noopener");
    revokeLater(url);
    return Boolean(opened);
  } catch {
    return false;
  }
}

/** Decode a data URL into bytes (used for image pages). */
export function dataUrlToBytes(dataUrl: string): Uint8Array {
  const comma = dataUrl.indexOf(",");
  const header = dataUrl.slice(0, comma);
  const payload = dataUrl.slice(comma + 1);
  const isBase64 = /;base64/i.test(header);
  if (!isBase64) {
    const decoded = decodeURIComponent(payload);
    const bytes = new Uint8Array(decoded.length);
    for (let index = 0; index < decoded.length; index += 1) bytes[index] = decoded.charCodeAt(index) & 255;
    return bytes;
  }
  const binary = atob(payload);
  const bytes = new Uint8Array(binary.length);
  for (let index = 0; index < binary.length; index += 1) bytes[index] = binary.charCodeAt(index);
  return bytes;
}

/** Build a filesystem-safe filename from the viewer's title. */
export function sanitizeFilename(title: string, extension: string, pageNumber?: number | null): string {
  const invalid = /[<>:"/\\|?*\u0000-\u001f]/g;
  let base = (title || "document").trim().replace(invalid, "_").replace(/\s+/g, " ");
  // Strip an existing extension; the caller controls the final one.
  base = base.replace(/\.(pdf|docx?|pptx?|xlsx?|jpe?g|png)$/i, "");
  if (!base) base = "document";
  if (base.length > 120) base = base.slice(0, 120).trim();
  const suffix = typeof pageNumber === "number" && pageNumber > 0 ? `-page-${String(pageNumber).padStart(3, "0")}` : "";
  return `${base}${suffix}.${extension}`;
}

/** Best-effort document title: Drive metadata, then aria, then document.title. */
export function readDocumentTitle(): string {
  const meta = document.querySelector('meta[itemprop="name"]') as HTMLMetaElement | null;
  const candidates = [
    meta?.content,
    document.querySelector('[data-tooltip*="."]')?.getAttribute("data-tooltip"),
    document.title?.replace(/\s*-\s*Google (Drive|Dokumen|Docs|Slides).*$/i, ""),
    document.title,
  ];
  for (const candidate of candidates) {
    const value = (candidate || "").trim();
    if (value && !/^(Google Drive|Google Docs|Google)$/i.test(value)) return value;
  }
  return "document";
}
