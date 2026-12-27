/**
 * The settings panel: every knob the engine actually honours, no dead options.
 *
 * Mobile-first layout: full-width controls, 40 px tap targets, a single column
 * below 400 px, and the whole panel capped to the viewport so a phone can reach
 * the Start button with one thumb.
 */

import type { DownloadMode, ImageFormat, TextMode } from "../types/contracts";
import { hasNativeDownload, settingsStore } from "../platform";
import { el } from "./dom";

export interface PanelValues {
  mode: DownloadMode;
  imageFormat: ImageFormat;
  imageQuality: number;
  maxLongEdge: number;
  pageRange: string;
  pageStride: number;
  text: TextMode;
  zoomControls: boolean;
  preferNative: boolean;
  tryNativeCopy: boolean;
}

export interface PanelOptions {
  /** DOM id for the panel element; hosts use it to find the panel again. */
  id?: string;
  onStart: () => void;
  onClose: () => void;
  onPreflight?: () => void;
}

const STORAGE_KEY = "gdrive-pdf-rescue:settings:v1";

export interface PanelController {
  element: HTMLDivElement;
  values: () => PanelValues;
  setBusy: (busy: boolean) => void;
  setStatus: (text: string) => void;
  setError: (text: string | null) => void;
  setHint: (text: string | null) => void;
  open: () => void;
  close: () => void;
  isOpen: () => boolean;
  destroy: () => void;
}

/** "1-5, 8, 11-13" -> [1,2,3,4,5,8,11,12,13]; empty -> null (= all pages). */
export function parsePageRange(input: string): number[] | null {
  const text = (input || "").trim();
  if (!text) return null;
  const pages = new Set<number>();
  for (const part of text.split(/[,\s]+/)) {
    if (!part) continue;
    const range = part.match(/^(\d+)\s*[-–]\s*(\d+)$/);
    if (range) {
      const start = Number(range[1]);
      const end = Number(range[2]);
      if (!Number.isSafeInteger(start) || !Number.isSafeInteger(end) || start < 1 || end < 1) return null;
      const [low, high] = start <= end ? [start, end] : [end, start];
      // Reject an out-of-control range instead of silently truncating it.
      if (high - low + 1 > 20000) return null;
      for (let page = low; page <= high; page += 1) pages.add(page);
      continue;
    }
    if (!/^\d+$/.test(part)) return null;
    const single = Number(part);
    if (!Number.isSafeInteger(single) || single < 1 || single > 20000) return null;
    pages.add(single);
  }
  return pages.size > 0 ? [...pages].sort((a, b) => a - b) : null;
}

/**
 * Settings survive a reload. The userscript manager's value store is preferred
 * (it is per-script and survives origin changes, which matters on Drive); a
 * plain page falls back to localStorage.
 */
function loadSettings(): Partial<PanelValues> {
  const fromManager = settingsStore.get<PanelValues | null>(STORAGE_KEY, null);
  if (fromManager && typeof fromManager === "object") return fromManager;
  try {
    const raw = localStorage.getItem(STORAGE_KEY);
    return raw ? (JSON.parse(raw) as Partial<PanelValues>) : {};
  } catch {
    return {};
  }
}

function persist(values: PanelValues): void {
  if (hasNativeDownload()) settingsStore.set(STORAGE_KEY, values);
  try {
    localStorage.setItem(STORAGE_KEY, JSON.stringify(values));
  } catch {
    /* private mode / quota: settings are a convenience, never a requirement */
  }
}

function selectField(label: string, hint: string, control: HTMLSelectElement): HTMLElement {
  return el("div", { class: "gdpr-field" }, [
    el("label", { text: label, for: control.id }),
    control,
    hint ? el("small", { text: hint }) : null,
  ]);
}

function numberField(
  label: string,
  hint: string,
  control: HTMLInputElement,
): HTMLElement {
  return el("div", { class: "gdpr-field" }, [
    el("label", { text: label, for: control.id }),
    control,
    hint ? el("small", { text: hint }) : null,
  ]);
}

function checkbox(label: string, control: HTMLInputElement, hint?: string): HTMLElement {
  return el("label", { class: "gdpr-check" }, [
    control,
    el("span", {}, [el("strong", { text: label }), hint ? el("small", { text: ` ${hint}` }) : null]),
  ]);
}

export function createPanel(options: PanelOptions, id = options.id ?? ""): PanelController {
  const saved = loadSettings();
  let panelId = 0;

  const modeSelect = el("select", { id: `${id}-mode` }, [
    el("option", { value: "fast", text: "Fast — capture as shown (recommended)" }),
    el("option", { value: "hq", text: "High quality — re-render each page first" }),
  ]);
  modeSelect.value = saved.mode ?? "fast";

  const formatSelect = el("select", { id: `${id}-format` }, [
    el("option", { value: "jpeg", text: "JPEG — small files (default)" }),
    el("option", { value: "png", text: "PNG — lossless, much larger" }),
  ]);
  formatSelect.value = saved.imageFormat ?? "jpeg";

  const qualityInput = el("input", {
    id: `${id}-quality`,
    type: "number",
    min: "0.5",
    max: "1",
    step: "0.05",
    value: String(saved.imageQuality ?? 0.85),
  });

  const longEdgeInput = el("input", {
    id: `${id}-longedge`,
    type: "number",
    min: "600",
    max: "12000",
    step: "100",
    value: String(saved.maxLongEdge ?? 4000),
  });

  const rangeInput = el("input", {
    id: `${id}-range`,
    type: "text",
    placeholder: "All pages, or e.g. 1-5, 8, 11-13",
    value: saved.pageRange ?? "",
  });

  const strideInput = el("input", {
    id: `${id}-stride`,
    type: "number",
    min: "1",
    max: "50",
    step: "1",
    value: String(saved.pageStride ?? 1),
  });

  const textSelect = el("select", { id: `${id}-text` }, [
    el("option", { value: "invisible", text: "Invisible, searchable (default)" }),
    el("option", { value: "visible", text: "Visible overlay (debugging)" }),
    el("option", { value: "off", text: "Off — image only" }),
  ]);
  textSelect.value = saved.text ?? "invisible";

  const nativeInput = el("input", { id: `${id}-native`, type: "checkbox" });
  nativeInput.checked = saved.preferNative ?? true;

  const zoomInput = el("input", { id: `${id}-zoom`, type: "checkbox" });
  zoomInput.checked = saved.zoomControls ?? false;

  const nativeCopyInput = el("input", { id: `${id}-nativecopy`, type: "checkbox" });
  nativeCopyInput.checked = saved.tryNativeCopy ?? false;

  const status = el("p", { class: "gdpr-status" });
  const hint = el("p", { class: "gdpr-hint" });
  hint.hidden = true;
  const error = el("p", { class: "gdpr-error" });
  error.hidden = true;

  const startButton = el("button", { class: "gdpr-button", type: "button", text: "Start rescue" });
  const preflightButton = el("button", {
    class: "gdpr-button gdpr-button--ghost",
    type: "button",
    text: "Check first",
  });
  const closeButton = el("button", {
    class: "gdpr-button gdpr-button--ghost",
    type: "button",
    text: "Close",
    "aria-label": "Close the rescue panel",
  });

  const element = el("div", { class: "gdpr-panel", id: id || undefined, role: "dialog", "aria-label": "PDF rescue settings" }, [
    el("p", { class: "gdpr-title", text: "Rescue this document" }),
    el("p", {
      class: "gdpr-sub",
      text: "Pages are captured from what this viewer displays and rebuilt into a PDF on your device.",
    }),
    status,
    selectField("Quality mode", "High quality re-renders pages before capture; it is slower.", modeSelect),
    el("div", { class: "gdpr-row" }, [
      selectField("Image format", "", formatSelect),
      numberField("JPEG quality", "0.5–1.0", qualityInput),
    ]),
    numberField("Max resolution (px)", "Long edge cap. 4000 keeps A4 text crisp.", longEdgeInput),
    numberField("Pages", "Leave empty for the whole document.", rangeInput),
    numberField("Every Nth page", "1 = every page. 5 = pages 1, 6, 11…", strideInput),
    selectField("Searchable text", "Overlays the viewer's text layer on the page images.", textSelect),
    checkbox("Use the download manager", nativeInput, "(Android/1DM: more reliable than a browser download)"),
    checkbox("Zoom while capturing", zoomInput, "(High quality mode only)"),
    checkbox("Try the original file first", nativeCopyInput, "(uses Drive's export link when allowed)"),
    el("div", { class: "gdpr-actions" }, [startButton, preflightButton]),
    el("div", { class: "gdpr-actions" }, [closeButton]),
    hint,
    error,
  ]);
  element.hidden = true;

  const readValues = (): PanelValues => ({
    mode: modeSelect.value === "hq" ? "hq" : "fast",
    imageFormat: formatSelect.value === "png" ? "png" : "jpeg",
    imageQuality: Math.min(1, Math.max(0.5, Number.parseFloat(qualityInput.value) || 0.85)),
    maxLongEdge: Math.min(12000, Math.max(600, Number.parseInt(longEdgeInput.value, 10) || 4000)),
    pageRange: rangeInput.value,
    pageStride: Math.min(50, Math.max(1, Number.parseInt(strideInput.value, 10) || 1)),
    text: textSelect.value === "off" ? "off" : textSelect.value === "visible" ? "visible" : "invisible",
    zoomControls: zoomInput.checked,
    preferNative: nativeInput.checked,
    tryNativeCopy: nativeCopyInput.checked,
  });

  const onStartClick = () => {
    persist(readValues());
    options.onStart();
  };
  const onPreflightClick = () => options.onPreflight?.();
  const onCloseClick = () => options.onClose();
  panelId += 1;
  startButton.addEventListener("click", onStartClick);
  preflightButton.addEventListener("click", onPreflightClick);
  closeButton.addEventListener("click", onCloseClick);

  const controller: PanelController = {
    element,
    values: readValues,
    setBusy(busy: boolean) {
      startButton.disabled = busy;
      preflightButton.disabled = busy;
      startButton.textContent = busy ? "Working…" : "Start rescue";
    },
    setStatus(text: string) {
      status.textContent = text;
      status.hidden = !text;
    },
    setError(text: string | null) {
      error.textContent = text ?? "";
      error.hidden = !text;
    },
    setHint(text: string | null) {
      hint.textContent = text ?? "";
      hint.hidden = !text;
    },
    open() {
      element.hidden = false;
    },
    close() {
      element.hidden = true;
    },
    isOpen() {
      return !element.hidden;
    },
    destroy() {
      startButton.removeEventListener("click", onStartClick);
      preflightButton.removeEventListener("click", onPreflightClick);
      closeButton.removeEventListener("click", onCloseClick);
      element.remove();
    },
  };

  void panelId;
  return controller;
}
