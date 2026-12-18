/** One transient message, dismissible, never blocking the page. */
import { el } from "./dom";

let current: HTMLDivElement | null = null;
let timer: number | null = null;

export function toast(message: string, durationMs = 3200): void {
  if (typeof document === "undefined") return;
  if (!current) {
    current = el("div", { class: "gdpr-toast", role: "status", "aria-live": "polite" });
    document.body.appendChild(current);
  }
  current.textContent = message;
  current.hidden = false;
  if (timer !== null) clearTimeout(timer);
  timer = window.setTimeout(() => {
    if (current) current.hidden = true;
    timer = null;
  }, durationMs);
}

export function clearToast(): void {
  if (timer !== null) clearTimeout(timer);
  timer = null;
  current?.remove();
  current = null;
}
