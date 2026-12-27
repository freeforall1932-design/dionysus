/**
 * Preflight: work out what this viewer is and whether a *better* route than
 * raster capture exists, before spending minutes on capture.
 *
 * Order of preference, cheapest first:
 *  1. A direct export/download URL the viewer itself exposes. If the toolbar has
 *     a working download button, the honest answer is "just click it".
 *  2. A raw PDF byte stream reachable from the page (Drive's `?export=download`
 *     or the viewer's own blob fetch). If the bytes are there, a rescue should
 *     hand back the real file — perfect text fidelity, original quality, one
 *     request — instead of re-rasterising images.
 *  3. Raster capture (the fallback every source project implemented).
 *
 * Nothing here downloads anything: it only reports capabilities, so the UI can
 * tell the user what this particular document allows.
 */

import { extractFileId } from "../config/targets";
import type { PreflightReport } from "../types/contracts";
import { readResponseBytes, readResponsePrefix } from "./network";
import { probeViewer } from "./viewer";

/** Direct exports are allowed to be large, but never unbounded. */
export const MAX_DIRECT_PDF_BYTES = 100 * 1024 * 1024;
const PDF_HEADER_BYTES = 5;

const EXPORT_TEMPLATES = [
  // Drive's own export route. Fails with a sign-in page for restricted files,
  // which is why the result is verified rather than assumed.
  "https://drive.google.com/uc?export=download&id={id}",
  "https://drive.google.com/uc?id={id}&export=download",
];

export interface PreflightOptions {
  root?: ParentNode | null;
  /** Probe the network for a raw PDF. Off by default: it is a real request. */
  probeRawBytes?: boolean;
  signal?: AbortSignal;
}

function hasEnabledDownloadButton(root: ParentNode | null): boolean {
  if (!root || typeof root.querySelectorAll !== "function") return false;
  const candidates = Array.from(
    root.querySelectorAll("[data-tooltip*='Download' i], [aria-label*='Download' i], [aria-label*='Unduh' i]"),
  );
  return candidates.some((element) => {
    const button = element as HTMLButtonElement;
    if (button.disabled) return false;
    if (element.getAttribute("aria-disabled") === "true") return false;
    return true;
  });
}

/** Is `url` a PDF? Reads the first bytes instead of trusting Content-Type. */
async function looksLikePdf(url: string, signal?: AbortSignal): Promise<boolean> {
  try {
    const response = await fetch(url, {
      credentials: "include",
      headers: { Range: "bytes=0-1023" },
      signal,
    });
    if (!response.ok && response.status !== 206) return false;
    const header = await readResponsePrefix(response, PDF_HEADER_BYTES);
    // "%PDF-" — every PDF starts with it, whatever the transport says. The
    // body is cancelled after these five bytes even if Range was ignored.
    return (
      header[0] === 0x25 && header[1] === 0x50 && header[2] === 0x44 && header[3] === 0x46 && header[4] === 0x2d
    );
  } catch {
    return false;
  }
}

export async function preflight(options: PreflightOptions = {}): Promise<PreflightReport> {
  const { root = document, probeRawBytes = false, signal } = options;
  const { info } = probeViewer(root);

  const suggestions: string[] = [];
  if (hasEnabledDownloadButton(root)) {
    suggestions.push(
      "This document shows an enabled Download button. Using it gives you the original file, so try it first.",
    );
  }

  const fileId = extractFileId(info.docUrl);
  let rawPdfUrl: string | null = null;
  if (fileId) {
    if (probeRawBytes) {
      for (const template of EXPORT_TEMPLATES) {
        const candidate = template.replace("{id}", fileId);
        // eslint-disable-next-line no-await-in-loop -- sequential by design: stop at the first hit
        if (await looksLikePdf(candidate, signal)) {
          rawPdfUrl = candidate;
          suggestions.push("A direct PDF export link responded with real PDF bytes for this document.");
          break;
        }
      }
      if (!rawPdfUrl) {
        suggestions.push(
          "No direct export link served a PDF, so this document will be rebuilt from the pages on screen.",
        );
      }
    } else {
      suggestions.push("Run a preflight with raw-byte probing to test whether the original PDF can be fetched directly.");
    }
  }

  if (info.expectedPages === null) {
    suggestions.push("The viewer does not report a page total, so completeness is checked against the page placeholders.");
  }

  return {
    kind: info.kind,
    expectedPages: info.expectedPages,
    visiblePages: info.pageElements,
    suggestions,
    rawPdfUrl,
    docUrl: info.docUrl,
  };
}

/** Fetch the real PDF when preflight found a working export link. */
export async function fetchRawPdf(
  url: string,
  signal?: AbortSignal,
  maxBytes = MAX_DIRECT_PDF_BYTES,
): Promise<Uint8Array | null> {
  try {
    const response = await fetch(url, { credentials: "include", signal });
    if (!response.ok) return null;
    const bytes = await readResponseBytes(response, maxBytes);
    if (!(bytes[0] === 0x25 && bytes[1] === 0x50 && bytes[2] === 0x44 && bytes[3] === 0x46 && bytes[4] === 0x2d)) {
      return null;
    }
    return bytes;
  } catch {
    return null;
  }
}
