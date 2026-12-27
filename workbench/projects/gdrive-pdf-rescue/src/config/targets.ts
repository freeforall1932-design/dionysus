/**
 * Where the rescue engine is allowed to act, and what a rendered PDF page looks
 * like in each of Google's viewers.
 *
 * Kept as one table so the userscript header, the extension manifest and the
 * runtime checks cannot drift apart.
 */

import targetConfig from "./targets.json";

export const PREVIEW_HOSTNAMES: readonly string[] = targetConfig.previewHosts;

/** UserScript / content-script match patterns, one per preview host. */
export const INJECTION_MATCHES: string[] = PREVIEW_HOSTNAMES.map(
  (hostname) => `https://${hostname}/*`,
);

/**
 * Google's PDF viewer renders each page to a raster and exposes it as a blob URL
 * owned by a *.google.com origin:
 *   blob:https://drive.google.com/...
 *   blob:https://docs.google.com/...
 * Captured "screenshot" images that are NOT page rasters (toolbar icons,
 * avatars, thumbnails) are filtered out by size and container checks instead.
 */
export const PAGE_IMAGE_PREFIX = "blob:https://";

/** Viewer chrome that means "this page is showing a Google document preview". */
export const VIEWER_ROOT_SELECTORS = [
  ".ndfHFb-c4YZDc-Wrql6b", // legacy Drive PDF viewer plugin root
  ".ndfHFb-c4YZDc", // Drive viewer shell
  "[data-viewer-state]", // Docs/Drive preview surface
  ".pdfViewer", // Drive's newer PDF viewer
  ".drive-viewer-paginated-scroll-container",
  "#drive-viewer-toolbar-button",
] as const;

/** Elements that carry a page index, used as a stable capture identity. */
export const PAGE_CONTAINER_SELECTORS = [
  "[data-page-number]",
  "[data-page-index]",
  "[data-page]",
  ".page",
  ".pdf-page",
  "[aria-label*='Page']",
  "[aria-label*='page']",
  "[aria-label*='Halaman']",
  "[aria-label*='Seite']",
  "[aria-label*='Página']",
] as const;

export function isGoogleHostname(hostname: string): boolean {
  if (typeof hostname !== "string" || !hostname) return false;
  return hostname === "google.com" || hostname.endsWith(".google.com");
}

export function isGoogleUrl(urlLike: string): boolean {
  if (typeof urlLike !== "string" || !urlLike.trim()) return false;
  try {
    return isGoogleHostname(new URL(urlLike, "https://drive.google.com").hostname);
  } catch {
    return false;
  }
}

/** True for a blob URL whose backing origin is Google. */
export function isGoogleBlobUrl(src: string): boolean {
  if (typeof src !== "string" || !src.startsWith(PAGE_IMAGE_PREFIX)) return false;
  try {
    return isGoogleHostname(new URL(src.slice("blob:".length)).hostname);
  } catch {
    return false;
  }
}

export function isPreviewHost(urlLike: string): boolean {
  if (typeof urlLike !== "string" || !urlLike.trim()) return false;
  try {
    const { hostname } = new URL(urlLike, "https://drive.google.com");
    return (PREVIEW_HOSTNAMES as readonly string[]).includes(hostname);
  } catch {
    return false;
  }
}

/** `/file/d/<id>/view`, `/document/d/<id>/preview`, `/presentation/d/...` etc. */
export function isDocumentPath(pathname: string): boolean {
  if (typeof pathname !== "string") return false;
  return /^\/(?:file|document|presentation|spreadsheets|drawings)\/d\/[^/]+(?:\/(?:view|preview|edit|pub|mobilebasic))?(?:$|[/?#])/.test(
    pathname,
  );
}

export function extractFileId(urlLike: string): string | null {
  try {
    const url = new URL(urlLike, "https://drive.google.com");
    const match = url.pathname.match(/\/(?:file|document|presentation|spreadsheets|drawings)\/d\/([^/?#]+)/);
    return match?.[1] ?? null;
  } catch {
    return null;
  }
}

function sizeOf(value: unknown): number {
  return typeof value === "number" && Number.isFinite(value) ? value : 0;
}

/** A page raster is at least this large; icons and avatars never are. */
export const MIN_PAGE_EDGE = 200;

export function hasViewerPageImages(root: ParentNode | null = document): boolean {
  if (!root || typeof root.querySelectorAll !== "function") return false;
  const images = Array.from(root.querySelectorAll("img")) as HTMLImageElement[];
  return images.some((img) => {
    if (!isGoogleBlobUrl(img.src)) return false;
    const rect = typeof img.getBoundingClientRect === "function" ? img.getBoundingClientRect() : null;
    const width = Math.max(sizeOf(img.naturalWidth), sizeOf(rect?.width));
    const height = Math.max(sizeOf(img.naturalHeight), sizeOf(rect?.height));
    return width >= MIN_PAGE_EDGE && height >= MIN_PAGE_EDGE;
  });
}

export function hasViewerChrome(root: ParentNode | null = document): boolean {
  if (!root || typeof root.querySelector !== "function") return false;
  return VIEWER_ROOT_SELECTORS.some((selector) => {
    try {
      return Boolean(root.querySelector(selector));
    } catch {
      return false;
    }
  });
}

/** Should the floating UI install itself on this page, right now? */
export function shouldInstallUi(urlLike: string, root: ParentNode | null = document): boolean {
  if (!isPreviewHost(urlLike)) return false;
  try {
    const url = new URL(urlLike, "https://drive.google.com");
    if (isDocumentPath(url.pathname) && /(?:view|preview)/.test(url.pathname)) return true;
  } catch {
    /* fall through to DOM detection */
  }
  return hasViewerChrome(root) && hasViewerPageImages(root);
}
