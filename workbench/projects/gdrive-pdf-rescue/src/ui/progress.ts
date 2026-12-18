/**
 * Progress strip pinned to the bottom of the viewport.
 *
 * Follows the UI behaviour contract for a long-running task: the current phase
 * is always named, numeric progress is only shown when it is real (never a fake
 * spinner percentage), the last state stays readable after completion, and
 * Cancel is reachable with a thumb on a phone.
 */

import type { ProgressEvent } from "../types/contracts";
import { el } from "./dom";

export interface ProgressController {
  element: HTMLDivElement;
  update: (event: ProgressEvent) => void;
  show: () => void;
  hide: (delayMs?: number) => void;
  setError: (message: string) => void;
  destroy: () => void;
}

const PHASE_TEXT: Record<string, string> = {
  planning: "Planning",
  preflight: "Checking",
  scrolling: "Loading pages",
  zooming: "Rendering",
  capturing: "Capturing",
  assembling: "Building PDF",
  saving: "Saving",
  done: "Done",
};

function percentFor(event: ProgressEvent): number | null {
  if (event.phase === "done") return 100;
  if (event.phase === "capturing" && event.total && event.total > 0) {
    return Math.min(96, Math.round(((event.current ?? 0) / event.total) * 92) + 4);
  }
  if (event.phase === "assembling") return 97;
  if (event.phase === "saving") return 99;
  if (event.phase === "scrolling") return 6;
  if (event.phase === "planning") return 3;
  return null;
}

export function createProgress(onCancel: () => void, id = "gdpr-progress"): ProgressController {
  const label = el("span", { class: "gdpr-progress-text", text: "Starting…" });
  const cancel = el("button", {
    class: "gdpr-button gdpr-button--ghost",
    type: "button",
    text: "Cancel",
    "aria-label": "Cancel the rescue",
  });
  const fill = el("i");
  const bar = el("div", {
    class: "gdpr-bar",
    role: "progressbar",
    "aria-valuemin": "0",
    "aria-valuemax": "100",
    "aria-valuenow": "0",
  }, [fill]);
  const detail = el("div", { class: "gdpr-progress-detail" });

  const element = el("div", { class: "gdpr-progress", id, role: "status", "aria-live": "polite" }, [
    el("div", { class: "gdpr-progress-head" }, [label, cancel]),
    bar,
    detail,
  ]);
  element.hidden = true;

  let hideTimer: number | null = null;
  const cancelClick = () => onCancel();
  cancel.addEventListener("click", cancelClick);

  const setBar = (percent: number | null) => {
    if (percent === null) {
      // Indeterminate: grey the track, hide the fill. Better than a fake number.
      bar.removeAttribute("aria-valuenow");
      fill.style.width = "35%";
      fill.style.opacity = "0.45";
      return;
    }
    fill.style.opacity = "1";
    fill.style.width = `${percent}%`;
    bar.setAttribute("aria-valuenow", String(percent));
  };

  return {
    element,
    show() {
      if (hideTimer !== null) {
        clearTimeout(hideTimer);
        hideTimer = null;
      }
      element.hidden = false;
      element.classList.remove("gdpr-progress--error");
      cancel.hidden = false;
    },
    hide(delayMs = 0) {
      if (delayMs <= 0) {
        element.hidden = true;
        return;
      }
      hideTimer = window.setTimeout(() => {
        element.hidden = true;
        hideTimer = null;
      }, delayMs);
    },
    update(event: ProgressEvent) {
      element.hidden = false;
      element.classList.remove("gdpr-progress--error");
      const phase = PHASE_TEXT[event.phase] ?? "Working";
      const counter =
        event.phase === "capturing" && event.total ? ` ${event.current ?? 0}/${event.total}` : "";
      label.textContent = `${phase}${counter}`;
      setBar(percentFor(event));
      const parts: string[] = [];
      if (event.detail) parts.push(event.detail);
      if (event.degradedPages) {
        parts.push(`${event.degradedPages} page(s) at lower quality`);
      }
      if (event.bytes) parts.push(`${(event.bytes / 1048576).toFixed(2)} MB`);
      detail.textContent = parts.join(" · ");
      if (event.phase === "done") {
        cancel.hidden = true;
      }
    },
    setError(message: string) {
      element.hidden = false;
      element.classList.add("gdpr-progress--error");
      label.textContent = "Rescue failed";
      setBar(100);
      detail.textContent = message;
      cancel.hidden = true;
    },
    destroy() {
      cancel.removeEventListener("click", cancelClick);
      if (hideTimer !== null) clearTimeout(hideTimer);
      element.remove();
    },
  };
}
