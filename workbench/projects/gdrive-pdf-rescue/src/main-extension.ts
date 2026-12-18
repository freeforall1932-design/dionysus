/**
 * Extension entry point (MV3 content script + popup message bridge).
 *
 * The popup asks the content script to open the panel or to start a run with a
 * given quality preset. Messages are validated because the popup is not trusted
 * input: a stray page script cannot reach this handler without the extension id.
 */

import { attachUi, openPanel } from "./host/ui-host";
import { downloadPDF } from "./core/rescue";
import type { DownloadOptions } from "./types/contracts";

interface RuntimeMessage {
  type?: string;
  options?: Partial<DownloadOptions>;
}

function handle(message: RuntimeMessage): { ok: boolean; error?: string } {
  try {
    if (message?.type === "open-panel") {
      openPanel();
      return { ok: true };
    }
    if (message?.type === "start") {
      const preset = message.options && typeof message.options === "object" ? message.options : {};
      const safe: DownloadOptions = {
        mode: preset.mode === "hq" ? "hq" : "fast",
        imageFormat: preset.imageFormat === "png" ? "png" : "jpeg",
        imageQuality: typeof preset.imageQuality === "number" ? preset.imageQuality : undefined,
        text: preset.text === "off" || preset.text === "visible" ? preset.text : "invisible",
      };
      void downloadPDF(safe);
      return { ok: true };
    }
    return { ok: false, error: "unknown message" };
  } catch (error) {
    return { ok: false, error: error instanceof Error ? error.message : "failed" };
  }
}

function main(): void {
  attachUi({ watch: true });
  const chromium = (globalThis as { chrome?: { runtime?: { onMessage?: { addListener: (fn: (msg: unknown, sender: unknown, respond: (r: unknown) => void) => void) => void } } } }).chrome;
  chromium?.runtime?.onMessage?.addListener((message, _sender, respond) => {
    respond(handle((message ?? {}) as RuntimeMessage));
  });
}

if (document.readyState === "loading") {
  document.addEventListener("DOMContentLoaded", main, { once: true });
} else {
  main();
}
