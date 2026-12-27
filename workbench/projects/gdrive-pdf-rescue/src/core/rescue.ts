/**
 * The rescue pipeline.
 *
 *    preflight -> plan -> (direct export | sweep/seek -> capture -> assemble) -> save
 *
 * Design rules that the pipeline enforces:
 *  1. Never save a partial file silently. The captured page count is compared
 *     against the viewer's own total and the run fails (or reports degraded
 *     pages) instead of handing back a truncated PDF.
 *  2. Never hold the whole document in memory. Pages are encoded one at a time
 *     and their canvas released immediately — a 300-page document on a phone
 *     would otherwise need gigabytes.
 *  3. Always restore what we changed: zoom level and scroll position go back to
 *     where the user had them, even when the run is cancelled or throws.
 *  4. Prefer the real file when it is reachable (see preflight).
 */

import { sleep, throwIfAborted } from "./cancel";
import { createPdfBuilder } from "./assembler";
import { capturePage, releasePage } from "./capturer";
import { captureCanvasPage, findPageCanvas, canvasCoversPage } from "./dom-pdf";
import { fail, ERRORS, normalizeError, isAbortError } from "./errors";
import { buildPagePlan, readPageBox } from "./planner";
import { pageGeometry, type PageGeometry } from "./pixels";
import { fetchRawPdf } from "./preflight";
import { scanForPageImages, scanPageNodes, scanViewerPages } from "./scanner";
import { seek, sweep } from "./scroller";
import { extractTextItems } from "./text-layer";
import { findScrollContainer, probeViewer } from "./viewer";
import { zoomIn, zoomOut } from "./zoom";
import { readDocumentTitle, sanitizeFilename, saveBytes, dataUrlToBytes, mimeFor } from "./output";
import { IS_1DM } from "../config/build";
import type {
  CapturedPage,
  DownloadOptions,
  DownloadResult,
  PageCandidate,
  PagePlan,
  TextItem,
} from "../types/contracts";

const DEFAULT_OPTIONS = {
  mode: "fast" as const,
  imageFormat: "jpeg" as const,
  imageQuality: 0.85,
  maxLongEdge: 4000,
  pageStride: 1,
  output: "pdf" as const,
  text: "invisible" as const,
  primeAllPages: true,
  tryNativeCopy: false,
  preferNativeDownload: true,
  scrollDelay: 260,
  zoomControls: false,
};

interface ResolvedOptions extends Omit<Required<DownloadOptions>, "pages" | "signal" | "onProgress" | "root" | "scanOptions" | "expectedPageCount"> {
  pages: number[] | null;
  signal?: AbortSignal;
  onProgress: NonNullable<DownloadOptions["onProgress"]>;
  root?: ParentNode | null;
  scanOptions?: DownloadOptions["scanOptions"];
  expectedPageCount: number | null;
}

function resolveOptions(options: DownloadOptions): ResolvedOptions {
  const merged = { ...DEFAULT_OPTIONS, ...options } as ResolvedOptions;
  merged.pages = options.pages ?? null;
  merged.onProgress = options.onProgress ?? (() => void 0);
  merged.expectedPageCount = options.expectedPageCount ?? null;
  // The 1DM build always saves through the manager's GM_download: on Android a
  // page-initiated anchor click is frequently swallowed by the WebView, so the
  // blob: URL route is the only one that reaches the download dialog.
  if (IS_1DM) merged.preferNativeDownload = true;
  if (!(merged.imageQuality > 0 && merged.imageQuality <= 1)) {
    fail(ERRORS.INVALID_OPTION, "imageQuality must be between 0 and 1.");
  }
  if (merged.pageStride < 1) merged.pageStride = 1;
  merged.maxLongEdge = Math.max(600, Math.min(12000, merged.maxLongEdge));
  return merged;
}

/** Pages actually wanted, after the page list and stride filters. */
function selectPages(plans: PagePlan[], options: ResolvedOptions): PagePlan[] {
  // Stride refers to the document, not to an already-filtered page list. Thus
  // stride=2 means pages 1, 3, 5… even when an explicit page range is present.
  let selected = options.pageStride > 1
    ? plans.filter((plan) => plan.index % options.pageStride === 0)
    : plans;
  if (options.pages && options.pages.length > 0) {
    const wanted = new Set(options.pages);
    selected = selected.filter((plan) => plan.pageNumber !== null && wanted.has(plan.pageNumber));
  }
  return selected;
}

/**
 * Capture one planned page, choosing the cheapest reliable source:
 * page canvas -> page <img> raster -> seek then <img>.
 */
async function capturePlannedPage(
  plan: PagePlan,
  context: {
    container: HTMLElement | null;
    options: ResolvedOptions;
    signal?: AbortSignal;
    root: ParentNode;
  },
): Promise<{ page: CapturedPage; degraded: boolean; candidate: PageCandidate | null }> {
  const { container, options, signal, root } = context;

  const tryCanvas = (): CapturedPage | null => {
    if (!plan.candidate?.element && !container) return null;
    const pageNode = plan.candidate?.element?.closest(
      "[data-page-number], [data-page-index], .page, .pdf-page",
    ) ?? null;
    const canvas = findPageCanvas(pageNode ?? container ?? root);
    if (!canvas) return null;
    if (!canvasCoversPage(canvas, plan.cssWidth, plan.cssHeight)) return null;
    return captureCanvasPage(canvas, { maxLongEdge: options.maxLongEdge });
  };

  const fromCanvas = tryCanvas();
  if (fromCanvas) return { page: fromCanvas, degraded: false, candidate: plan.candidate };

  let candidate = plan.candidate;
  if (!candidate?.element && container) {
    candidate = await seek({
      container,
      plan,
      scrollDelay: options.scrollDelay,
      signal,
      root,
    });
  }

  if (!candidate) {
    // The page never rasterised. Give the viewer one more push by scrolling the
    // planned placeholder into view before declaring the page degraded.
    const nodes = scanPageNodes({ root });
    const node = plan.pageNumber !== null ? nodes[plan.pageNumber - 1] : nodes[plan.index];
    if (node) {
      node.scrollIntoView({ block: "center" });
      await sleep(options.scrollDelay, signal);
      const rescanned = scanViewerPages({ root }).candidates;
      candidate =
        plan.pageNumber !== null
          ? rescanned.find((item) => item.pageNumber === plan.pageNumber) ?? null
          : rescanned[plan.index] ?? null;
    }
  }

  if (!candidate) throw new Error("Page image not loaded");

  const page = await capturePage(
    {
      element: candidate.element,
      src: candidate.src,
      width: candidate.width,
      height: candidate.height,
    },
    { maxLongEdge: options.maxLongEdge },
  );

  // Degradation is decided later against the run's best raster (see below):
  // a page that never re-rendered at the sharper size is a degraded page.
  return { page, degraded: false, candidate };
}

/** A one-page-PDF per raster, for output: "images". */
function pageToImageBytes(page: CapturedPage, options: ResolvedOptions): Uint8Array {
  const format = options.imageFormat;
  const dataUrl = page.canvas.toDataURL(
    format === "png" ? "image/png" : "image/jpeg",
    format === "png" ? undefined : options.imageQuality,
  );
  return dataUrlToBytes(dataUrl);
}

export async function downloadPDF(options: DownloadOptions = {}): Promise<DownloadResult> {
  const resolved = resolveOptions(options);
  const { onProgress, signal } = resolved;
  const root = resolved.root ?? document;

  const report = (event: Parameters<NonNullable<DownloadOptions["onProgress"]>>[0]) => {
    try {
      onProgress(event);
    } catch {
      /* a broken progress handler must not break the rescue */
    }
  };

  const { info } = probeViewer(root);
  const title = resolved.filename ? resolved.filename.replace(/\.pdf$/i, "") : readDocumentTitle();

  report({ phase: "planning", detail: "Reading the viewer…" });

  // ---- 1. Preflight: is the real file reachable? ---------------------------
  let directBytes: Uint8Array | null = null;
  if (resolved.tryNativeCopy) {
    report({ phase: "preflight", detail: "Checking for a direct export…" });
    const probe = await fetchRawPdf(
      `https://drive.google.com/uc?export=download&id=${(info.docUrl.match(/\/d\/([^/?#]+)/) || [])[1] ?? ""}`,
      signal,
    );
    if (probe) directBytes = probe;
  }

  if (directBytes) {
    const filename = sanitizeFilename(title, "pdf");
    report({ phase: "saving", detail: "Saving the original PDF…", bytes: directBytes.byteLength });
    const saved = await saveBytes(directBytes, {
      filename,
      mime: mimeFor("pdf"),
      preferNative: resolved.preferNativeDownload,
      saveAs: resolved.saveAs,
      signal,
    });
    report({ phase: "done", detail: "Saved the original PDF", pageCount: 0, bytes: directBytes.byteLength });
    return {
      filename,
      pageCount: 0,
      degradedPages: 0,
      mode: resolved.mode,
      source: "pdfjs-raster",
      bytes: directBytes.byteLength,
      textFidelity: 1,
      transport: saved.transport,
      pages: [],
    };
  }

  // ---- 2. Plan every page ------------------------------------------------
  const container = info.scrollContainer ?? findScrollContainer(root);
  const originalScrollTop = container?.scrollTop ?? 0;

  let { candidates } = scanViewerPages({ root });
  if (candidates.length === 0) {
    fail(
      ERRORS.NO_PAGES_FOUND,
      "No rendered pages found. Open the document, wait for page 1 to appear, then run the rescue again.",
    );
  }

  const pageElements = scanPageNodes({ root });
  let plans = buildPagePlan({
    candidates,
    pageElements,
    expectedPages: resolved.expectedPageCount ?? info.expectedPages,
  });
  let wanted = selectPages(plans, resolved);

  if (wanted.length === 0) {
    fail(ERRORS.NO_PAGES_FOUND, "The page filter matched nothing. Clear the page list and retry.");
  }

  report({
    phase: "planning",
    detail: `${wanted.length} page${wanted.length === 1 ? "" : "s"} to capture`,
    total: wanted.length,
  });

  // ---- 3. Optional zoom for a sharper re-render --------------------------
  let zoomApplied = 0;
  if (resolved.zoomControls && resolved.mode === "hq") {
    report({ phase: "zooming", detail: "Zooming in for a sharper render…" });
    zoomApplied = await zoomIn(2, { root, delay: Math.max(180, resolved.scrollDelay / 2), signal });
  }

  try {
    // ---- 4. Sweep so virtualised pages mount at least once ----------------
    if (container) {
      report({ phase: "scrolling", detail: "Loading pages…" });
      const swept = await sweep({
        container,
        scrollDelay: resolved.scrollDelay,
        signal,
        root,
        onProgress: ({ found }) => report({ phase: "scrolling", detail: `Loading pages… ${found} seen` }),
      });
      if (swept.candidates.length > candidates.length) {
        candidates = swept.candidates;
        plans = buildPagePlan({
          candidates,
          pageElements: scanPageNodes({ root }),
          expectedPages: resolved.expectedPageCount ?? info.expectedPages,
        });
        wanted = selectPages(plans, resolved);
      }
    }

    // ---- 5. Capture + assemble --------------------------------------------
    const builder = resolved.output === "images" ? null : createPdfBuilder({
      imageFormat: resolved.imageFormat,
      imageQuality: resolved.imageQuality,
      textMode: resolved.text,
      title: title,
    });

    const savedImages: Array<{ pageNumber: number | null; bytes: Uint8Array }> = [];
    const pageReports: DownloadResult["pages"] = [];
    let missing = 0;
    let fallback: PageGeometry | null = null;
    const sources = new Set<string>();
    let extractedCharacters = 0;

    for (let index = 0; index < wanted.length; index += 1) {
      throwIfAborted(signal);
      const plan = wanted[index]!;
      report({
        phase: "capturing",
        current: index + 1,
        total: wanted.length,
        detail: `Capturing page ${plan.pageNumber ?? index + 1} of ${wanted.length}`,
      });

      let captured: CapturedPage;
      try {
        const result = await capturePlannedPage(plan, { container, options: resolved, signal, root });
        captured = result.page;
      } catch (error) {
        if (isAbortError(error)) throw error;
        // A page that never rasterised is missing, not degraded; it is counted
        // separately so the completeness check below can fail loudly.
        missing += 1;
        continue;
      }

      sources.add(captured.source);
      const geometry = pageGeometry(plan, fallback);
      fallback = geometry;

      if (resolved.text !== "off") {
        const node =
          captured.canvas && plan.candidate?.element
            ? plan.candidate.element.closest("[data-page-number], [data-page-index], .page, .pdf-page")
            : null;
        const items: TextItem[] = extractTextItems(node ?? null, geometry.width, geometry.height);
        captured.textItems = items;
        extractedCharacters += items.reduce((total, item) => total + item.text.replace(/\s/g, "").length, 0);
      }

      if (builder) {
        builder.addPage({
          page: captured,
          pageWidth: geometry.width,
          pageHeight: geometry.height,
          text: captured.textItems ?? null,
        });
        pageReports.push({
          pageNumber: plan.pageNumber,
          width: captured.width,
          height: captured.height,
          bytes: 0,
        });
      } else {
        const bytes = pageToImageBytes(captured, resolved);
        savedImages.push({ pageNumber: plan.pageNumber, bytes });
        pageReports.push({
          pageNumber: plan.pageNumber,
          width: captured.width,
          height: captured.height,
          bytes: bytes.byteLength,
        });
      }
      releasePage(captured);
      // Yield to the event loop so the progress UI paints on slow phones.
      await sleep(0, signal);
    }

    // Degraded = captured, but at a meaningfully smaller raster than this run's
    // best page (the viewer never re-rendered it sharper) + pages that failed.
    const longEdges = pageReports.map((page) => Math.max(page.width, page.height)).sort((a, b) => a - b);
    const medianLongEdge = longEdges.length > 0 ? longEdges[Math.floor(longEdges.length / 2)]! : 0;
    const degraded =
      missing + pageReports.filter((page) => Math.max(page.width, page.height) < medianLongEdge * 0.6).length;

    if (pageReports.length === 0) {
      fail(ERRORS.CAPTURE_FAILED, "No page could be captured. Reload the document and try again.");
    }

    const expected = resolved.expectedPageCount ?? info.expectedPages;
    if (
      expected !== null &&
      resolved.pages === null &&
      resolved.pageStride === 1 &&
      pageReports.length < expected
    ) {
      // Loud, but not silent: the caller gets a specific error instead of a
      // truncated file that looks complete.
      fail(
        ERRORS.INCOMPLETE_CAPTURE,
        `Only ${pageReports.length} of ${expected} pages could be captured. Scroll through the whole document once and retry, or lower the quality mode.`,
        { captured: pageReports.length, expected },
      );
    }

    // ---- 6. Save ---------------------------------------------------------
    report({ phase: "assembling", detail: "Building the PDF…" });
    let totalBytes = 0;
    let transport: DownloadResult["transport"] = "none";
    let filename = "";

    if (builder) {
      const bytes = builder.finish();
      totalBytes = bytes.byteLength;
      const extension = "pdf";
      filename = sanitizeFilename(title, extension);
      report({ phase: "saving", detail: "Saving…", bytes: totalBytes });
      const saved = await saveBytes(bytes, {
        filename,
        mime: mimeFor("pdf"),
        preferNative: resolved.preferNativeDownload,
        saveAs: resolved.saveAs,
        signal,
      });
      transport = saved.transport;
      if (transport === "none") {
        fail(ERRORS.SAVE_FAILED, "The file could not be saved. Try the console build or another browser.");
      }
    } else {
      for (let index = 0; index < savedImages.length; index += 1) {
        const image = savedImages[index]!;
        const extension = resolved.imageFormat === "png" ? "png" : "jpg";
        const name = sanitizeFilename(title, extension, image.pageNumber ?? index + 1);
        // eslint-disable-next-line no-await-in-loop -- downloads are serialised on purpose
        const saved = await saveBytes(image.bytes, {
          filename: name,
          mime: mimeFor(resolved.imageFormat === "png" ? "png" : "jpeg"),
          preferNative: resolved.preferNativeDownload,
          signal,
        });
        transport = saved.transport;
        totalBytes += saved.bytes;
        filename = name;
      }
    }

    // Text fidelity: characters the reader can now select vs characters a page
    // of this size should carry. A raster-only run reports 0, honestly.
    const expectedCharacters = pageReports.length * 900;
    const textScore =
      resolved.text === "off" || extractedCharacters === 0
        ? 0
        : Math.min(1, extractedCharacters / Math.max(1, expectedCharacters));

    report({
      phase: "done",
      detail: degraded > 0 ? `Saved with ${degraded} page(s) at lower quality` : "Saved",
      pageCount: pageReports.length,
      degradedPages: degraded,
      bytes: totalBytes,
    });

    return {
      filename,
      pageCount: pageReports.length,
      degradedPages: degraded,
      mode: resolved.mode,
      source: sources.size === 1 ? ([...sources][0] as DownloadResult["source"]) : "mixed",
      bytes: totalBytes,
      textFidelity: textScore,
      transport,
      pages: pageReports,
    };
  } finally {
    // Always give the user their viewer back.
    if (zoomApplied > 0) {
      try {
        await zoomOut(zoomApplied, { root, signal: undefined });
      } catch {
        /* best effort */
      }
    }
    if (container) {
      try {
        container.scrollTo({ top: originalScrollTop, behavior: "auto" });
      } catch {
        /* ignore */
      }
    }
  }
}

/** Diagnostics for the UI: what the engine can see right now. */
export function inspectViewer(root: ParentNode | null = document) {
  const probe = probeViewer(root);
  const scan = scanViewerPages({ root });
  return {
    kind: probe.info.kind,
    expectedPages: probe.info.expectedPages,
    pagePlaceholders: scanPageNodes({ root }).length,
    renderedPages: scan.candidates.length,
    knownPageNumbers: scan.knownPageNumbers,
    scrollContainer: Boolean(probe.info.scrollContainer),
    firstImageSrc: scanForPageImages({ root })[0]?.src?.slice(0, 60) ?? null,
  };
}

export { normalizeError, isAbortError, sleep };
