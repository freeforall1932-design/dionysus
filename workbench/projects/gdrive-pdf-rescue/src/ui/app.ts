/**
 * The page UI: one floating button, one settings panel, one progress strip.
 *
 * Install is idempotent and self-healing. Google is a single-page app, so the
 * viewer can appear, disappear and be replaced without a page load; the app
 * watches for that and tears its own UI down when the user navigates away from a
 * document, instead of leaving an orphaned button on the Drive file list.
 */

import { shouldInstallUi } from "../config/targets";
import { preflight } from "../core/preflight";
import { downloadPDF } from "../core/rescue";
import { inspectViewer } from "../core/rescue";
import { ERRORS, isAbortError, isRescueError, normalizeError } from "../core/errors";
import { getHostLabel, isAndroid } from "../platform";
import { IS_1DM } from "../config/build";
import type { DownloadOptions, DownloadResult, ProgressEvent } from "../types/contracts";
import { ensureStyles, el, copyText } from "./dom";
import { createPanel, parsePageRange, type PanelController, type PanelValues } from "./panel";
import { createProgress, type ProgressController } from "./progress";
import { clearToast, toast } from "./toast";

const ROOT_ID = "gdpr-root";
const BUTTON_ID = "gdpr-launch";
/** Stable DOM ids so the panel can be re-opened by any host (menu command, popup). */
const PANEL_ID = "gdpr-panel";
const PROGRESS_ID = "gdpr-progress";
const GLOBAL_INSTALLED = "__gdrivePdfRescueUi";

export interface UiOptions {
  autoOpen?: boolean;
  reuse?: boolean;
  onProgress?: (event: DownloadOptions extends never ? never : ProgressEvent) => void;
}

export interface UiApi {
  open: () => void;
  close: () => void;
  run: () => Promise<void>;
  cancel: () => void;
  inspect: () => unknown;
  destroy: () => void;
}

interface RootState {
  api: UiApi;
  root: HTMLDivElement;
  button: HTMLButtonElement;
  panel: PanelController;
  progress: ProgressController;
  teardown: () => void;
}

function valuesToOptions(values: PanelValues): DownloadOptions {
  return {
    mode: values.mode,
    imageFormat: values.imageFormat,
    imageQuality: values.imageQuality,
    maxLongEdge: values.maxLongEdge,
    pages: parsePageRange(values.pageRange),
    pageStride: values.pageStride,
    text: values.text,
    zoomControls: values.zoomControls,
    preferNativeDownload: values.preferNative,
    tryNativeCopy: values.tryNativeCopy,
    output: "pdf",
  };
}

function summaryOf(result: DownloadResult): string {
  const pages = `${result.pageCount} page${result.pageCount === 1 ? "" : "s"}`;
  const size = `${(result.bytes / 1048576).toFixed(2)} MB`;
  const quality = result.degradedPages > 0 ? ` · ${result.degradedPages} at lower quality` : "";
  return `Saved ${pages} · ${size}${quality}`;
}

export function installUi(options: UiOptions = {}): UiApi | null {
  if (typeof document === "undefined" || typeof window === "undefined") return null;

  const store = window as unknown as Record<string, RootState | undefined>;
  const existing = store[GLOBAL_INSTALLED];
  if (existing) {
    // A stored UI whose root is no longer in the document is stale (SPA render,
    // iframe swap, extension reload). Reuse only a live instance.
    const live = existing.root?.isConnected && existing.root.ownerDocument === document;
    if (live && options.reuse !== false) return existing.api;
    try {
      existing.teardown();
    } catch {
      /* continue with a fresh install */
    }
    delete store[GLOBAL_INSTALLED];
  }

  ensureStyles();
  document.getElementById(ROOT_ID)?.remove();
  document.getElementById(PROGRESS_ID)?.remove();

  const controller = new AbortController();
  let running = false;

  const launch = el("button", {
    id: BUTTON_ID,
    class: "gdpr-button",
    type: "button",
    text: "Download PDF",
    title: `Rescue PDFs that disable download, print or copy (${getHostLabel()})`,
    "aria-haspopup": "dialog",
  });

  const panel: PanelController = createPanel({
    id: PANEL_ID,
    onStart: () => void runRescue(),
    onClose: () => {
      panel.close();
      launch.focus();
    },
    onPreflight: () => void runPreflight(),
  });

  const progress: ProgressController = createProgress(() => {
    if (running) {
      controller.abort();
      progress.update({ phase: "saving", detail: "Cancelling…" });
    }
  }, PROGRESS_ID);

  const root = el("div", { class: "gdpr-root", id: ROOT_ID }, [panel.element, launch]);
  (document.body || document.documentElement).appendChild(root);
  (document.body || document.documentElement).appendChild(progress.element);

  const launchClick = () => {
    if (panel.isOpen()) {
      panel.close();
    } else {
      refreshStatus();
      panel.open();
    }
  };
  launch.addEventListener("click", launchClick);

  function refreshStatus(): void {
    try {
      const info = inspectViewer(document);
      const total = info.expectedPages ? `${info.expectedPages} pages` : "page total unknown";
      panel.setStatus(`${info.kind.replace("-", " ")} · ${total} · ${info.renderedPages} rendered now`);
      if (info.renderedPages === 0) {
        panel.setHint("No rendered pages yet. Wait for page 1 to appear, then press Start rescue.");
      } else {
        panel.setHint(null);
      }
    } catch {
      panel.setStatus("Viewer not recognised yet.");
    }
  }

  async function runPreflight(): Promise<void> {
    panel.setError(null);
    panel.setBusy(true);
    try {
      const report = await preflight({ probeRawBytes: true });
      const lines = [
        `${report.kind.replace("-", " ")}`,
        report.expectedPages ? `${report.expectedPages} pages reported` : "page total not reported",
        ...report.suggestions,
      ];
      panel.setStatus(lines.join(" · "));
      toast(report.rawPdfUrl ? "A direct export link responds for this document." : "Checked: capture is the route here.");
    } catch (error) {
      panel.setError(normalizeError(error).message);
    } finally {
      panel.setBusy(false);
    }
  }

  async function runRescue(): Promise<void> {
    if (running) return;
    running = true;
    panel.setBusy(true);
    panel.setError(null);
    progress.show();
    progress.update({ phase: "planning", detail: "Starting…" });

    const values = panel.values();
    const request: DownloadOptions = {
      ...valuesToOptions(values),
      signal: controller.signal,
      onProgress: (event) => {
        progress.update(event);
        options.onProgress?.(event);
      },
    };

    try {
      const result = await downloadPDF(request);
      progress.update({
        phase: "done",
        detail: summaryOf(result),
        pageCount: result.pageCount,
        degradedPages: result.degradedPages,
        bytes: result.bytes,
      });
      toast(summaryOf(result), 4200);
      panel.close();
      progress.hide(result.degradedPages > 0 ? 5200 : 2200);
    } catch (error) {
      if (isAbortError(error) || (isRescueError(error) && error.code === ERRORS.ABORTED)) {
        progress.update({ phase: "done", detail: "Canceled" });
        progress.hide(900);
      } else {
        const normalized = normalizeError(error);
        progress.setError(normalized.message);
        panel.setError(normalized.message);
        // Keep the bytes reachable: offer the diagnostics on the panel.
        if (normalized.code === ERRORS.INCOMPLETE_CAPTURE) {
          panel.setHint("Tip: scroll to the last page once, then start again.");
        }
        void copyText(`[gdrive-pdf-rescue] ${normalized.code}: ${normalized.message}`);
      }
    } finally {
      running = false;
      panel.setBusy(false);
    }
  }

  const api: UiApi = {
    open: () => {
      refreshStatus();
      panel.open();
    },
    close: () => panel.close(),
    run: runRescue,
    cancel: () => controller.abort(),
    inspect: () => inspectViewer(document),
    destroy: () => teardown(),
  };

  function teardown(): void {
    try {
      controller.abort();
    } catch {
      /* ignore */
    }
    launch.removeEventListener("click", launchClick);
    panel.destroy();
    progress.destroy();
    root.remove();
    clearToast();
    const store = window as unknown as Record<string, RootState | undefined>;
    if (store[GLOBAL_INSTALLED]?.api === api) delete store[GLOBAL_INSTALLED];
  }

  const state: RootState = { api, root, button: launch, panel, progress, teardown };
  (window as unknown as Record<string, RootState | undefined>)[GLOBAL_INSTALLED] = state;

  if (isAndroid()) {
    launch.title += " · tip: keep this tab open until the download starts";
  }

  // The 1DM build is Android-only by construction, and 1DM does not always
  // advertise an Android user agent, so the advice is tied to the build too.
  if (IS_1DM) {
    launch.title += " · 1DM: keep the tab in the foreground until the download dialog opens";
  }

  if (options.autoOpen) api.open();
  return api;
}

/**
 * Watch the SPA for a document viewer appearing or going away.
 *
 * Bounded by an optional `stopAfterMs`, and always idempotent: it installs the UI
 * once, uninstalls it when the URL stops being a document, and re-installs when
 * the user opens another document.
 */
export function watchForViewer(stopAfterMs = 0): () => void {
  if (typeof window === "undefined" || typeof document === "undefined") return () => void 0;

  const sync = () => {
    const wanted = shouldInstallUi(location.href, document);
    const installed = (window as unknown as Record<string, RootState | undefined>)[GLOBAL_INSTALLED];
    if (wanted && !installed) installUi({ reuse: false });
    if (!wanted && installed) installed.teardown();
  };

  sync();
  const observer = new MutationObserver(() => sync());
  observer.observe(document.documentElement, { childList: true, subtree: true });

  let stopTimer: number | null = null;
  if (stopAfterMs > 0) {
    stopTimer = window.setTimeout(() => observer.disconnect(), stopAfterMs);
  }

  return () => {
    observer.disconnect();
    if (stopTimer !== null) clearTimeout(stopTimer);
  };
}
