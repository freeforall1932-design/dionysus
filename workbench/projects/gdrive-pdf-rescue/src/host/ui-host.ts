/**
 * Assembles the UI once, for every build shape (userscript, extension, console).
 *
 * The UI owns its own top-level node and namespaced classes instead of a shadow
 * root: Google's viewer is aggressive about styling form controls, and the
 * namespaced `gdpr-*` classes plus `!important`-free, specificity-high rules keep
 * the panel intact without depending on shadow DOM support (older Android
 * WebViews used by 1DM may not have it).
 */

import { installUi, watchForViewer, type UiApi } from "../ui/app";

export interface AttachOptions {
  autoOpen?: boolean;
  watch?: boolean;
  stopAfterMs?: number;
}

export interface AttachResult {
  api: UiApi | null;
  stopWatching: () => void;
}

export function attachUi(options: AttachOptions = {}): AttachResult {
  const { autoOpen = false, watch = true, stopAfterMs = 0 } = options;
  let stopWatching: () => void = () => void 0;

  if (watch) {
    stopWatching = watchForViewer(stopAfterMs);
  }

  const api = installUi({ autoOpen });
  return { api, stopWatching };
}

/**
 * Re-open, or install then open, the panel.
 *
 * Menu commands and the extension popup call this: it works whether or not the
 * auto-installer has already put the UI on the page, and never creates a second
 * copy (installUi() is idempotent by design).
 */
export function openPanel(): UiApi | null {
  const api = installUi({ autoOpen: true });
  api?.open();
  return api;
}

/** Expose the engine on a global so the console build can be driven by hand. */
export function exposeGlobal(key: string, value: unknown): void {
  (globalThis as unknown as Record<string, unknown>)[key] = value;
}
