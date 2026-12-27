/**
 * Platform capabilities: what the host (userscript manager, extension, or plain
 * page console) lets this script do.
 *
 * Everything is feature-detected, never guessed from the user agent alone, and
 * every privileged call is wrapped so one missing API cannot abort a rescue.
 */

import type { RescueBridge } from "./types/contracts";

export type HostKind = "1dm" | "tampermonkey" | "violentmonkey" | "greasemonkey" | "extension" | "console";

interface UserscriptSandbox {
  GM_info?: { scriptHandler?: string; version?: string; script?: { version?: string } };
  GM?: Record<string, unknown>;
  [key: string]: unknown;
}

function sandbox(): UserscriptSandbox {
  // In every manager this code runs in the page's own global; the manager only
  // injects the GM_* functions. Reading them off globalThis avoids `window.GM_*`
  // access patterns that some managers reject.
  return globalThis as unknown as UserscriptSandbox;
}

type AnyFn = (...args: unknown[]) => unknown;

function fn(name: string): AnyFn | null {
  const scope = sandbox() as Record<string, unknown>;
  const candidate = scope[name];
  return typeof candidate === "function" ? (candidate as AnyFn) : null;
}

/** Prefer the namespace form (GM.download) when the manager provides it. */
function namespaced(name: string): AnyFn | null {
  const ns = (sandbox() as Record<string, unknown>).GM;
  if (!ns || typeof ns !== "object") return null;
  const candidate = (ns as Record<string, unknown>)[name];
  return typeof candidate === "function" ? (candidate as AnyFn) : null;
}

export function getHostKind(): HostKind {
  const info = sandbox().GM_info;
  const handler = String(info?.scriptHandler || "");
  if (/1dm/i.test(handler)) return "1dm";
  if (/tampermonkey/i.test(handler)) return "tampermonkey";
  if (/violentmonkey/i.test(handler)) return "violentmonkey";
  if (/greasemonkey/i.test(handler)) return "greasemonkey";
  if (info) return "extension";
  const chromium = (globalThis as { chrome?: { runtime?: unknown } }).chrome;
  if (chromium?.runtime) return "extension";
  return "console";
}

export function getHostLabel(): string {
  const info = sandbox().GM_info;
  const handler = String(info?.scriptHandler || "").trim();
  const version = String(info?.script?.version || info?.version || "").trim();
  if (handler) return version ? `${handler} ${version}` : handler;
  return getHostKind() === "extension" ? "browser extension" : "page console";
}

export function isAndroid(): boolean {
  if (typeof navigator === "undefined") return false;
  const ua = navigator.userAgent || "";
  return /android/i.test(ua) || /1dm/i.test(getHostKind());
}

/** True when the host exposes any download primitive beyond a blob anchor. */
export function hasNativeDownload(): boolean {
  return Boolean(fn("GM_download") || namespaced("download"));
}

export interface NativeDownloadResult {
  ok: boolean;
  started: boolean;
  error?: string;
}

/**
 * Ask the manager to save a blob URL.
 *
 * 1DM notes that matter here (its own reference, 1DM 20.x):
 *  - GM_download takes URL strings only, never a Blob/File;
 *  - a blob: or data: link always opens the browser's download dialog, which
 *    is exactly what we want on Android where a page-initiated anchor click is
 *    often swallowed by the WebView;
 *  - onload can mean "queued", so it is not proof the file was written. The
 *    caller always keeps the anchor fallback and treats this as best-effort.
 */
export function nativeDownload(
  url: string,
  filename: string,
  saveAs = false,
  onError: ((error: unknown) => void) | null = null,
): NativeDownloadResult {
  let returning = true;
  let loaded = false;
  let errorReported = false;
  let synchronousFailure: NativeDownloadResult | null = null;
  const failure = (error: unknown): NativeDownloadResult => ({
    ok: false,
    started: false,
    error: error instanceof Error ? error.message : String(error),
  });
  const reportError = (error: unknown) => {
    if (loaded || errorReported) return;
    errorReported = true;
    // A callback fired during the initiating call is returned synchronously so
    // saveBytes can choose its normal fallback exactly once. Later errors are
    // delivered to the caller, which can still use the blob anchor.
    if (returning) synchronousFailure = failure(error);
    else if (onError) {
      try {
        onError(error);
      } catch {
        // A fallback failure must not become an unhandled manager error.
      }
    }
  };
  const onload = () => {
    if (!errorReported) loaded = true;
  };
  const onerror = (error: unknown) => reportError(error);
  const observe = (returned: unknown) => {
    // GM.download commonly returns a Promise, while GM_download uses callbacks.
    // Observe both without waiting for the transfer to finish.
    if (returned && typeof (returned as PromiseLike<unknown>).then === "function") {
      void Promise.resolve(returned).then(onload, reportError);
    }
  };
  try {
    const gmDownload = fn("GM_download");
    const gmNamespaceDownload = namespaced("download");
    const details = { url, name: filename, saveAs, onload, onerror };
    if (gmNamespaceDownload) {
      observe(gmNamespaceDownload(details));
    } else if (gmDownload) {
      observe(gmDownload(details));
    } else {
      returning = false;
      return { ok: false, started: false, error: "no native download API" };
    }
    returning = false;
    if (synchronousFailure) return synchronousFailure;
    return { ok: true, started: true };
  } catch (error) {
    returning = false;
    return failure(error);
  }
}

export type MenuCommand = { label: string; run: () => void };

/** Register menu commands (userscript) and return a disposer. */
export function registerMenuCommands(commands: MenuCommand[]): () => void {
  const register = fn("GM_registerMenuCommand") || namespaced("registerMenuCommand");
  if (!register) return () => void 0;
  const ids: Array<number | string> = [];
  for (const command of commands) {
    try {
      const id = register(command.label, command.run);
      if (typeof id === "number" || typeof id === "string") ids.push(id);
    } catch {
      /* the menu is a convenience; never fail the script over it */
    }
  }
  const unregister = fn("GM_unregisterMenuCommand") || namespaced("unregisterMenuCommand");
  return () => {
    if (!unregister) return;
    for (const id of ids) {
      try {
        unregister(id);
      } catch {
        /* ignore */
      }
    }
  };
}

/** Persistent-ish settings through the manager's value store, if it has one. */
export const settingsStore = {
  get<T>(key: string, fallback: T): T {
    const read = fn("GM_getValue") || namespaced("getValue");
    if (!read) return fallback;
    try {
      const value = read(key, fallback);
      return (value === undefined ? fallback : value) as T;
    } catch {
      return fallback;
    }
  },
  set(key: string, value: unknown): void {
    const write = fn("GM_setValue") || namespaced("setValue");
    if (!write) return;
    try {
      write(key, value);
    } catch {
      /* storage is optional */
    }
  },
};

/**
 * Optional heavy bridge: pixel→JPEG→PDF encoding without the jsPDF blob path.
 * The release build injects `bridge-pixels.js` as a page script; when absent the
 * engine falls back to the bundled jsPDF writer, which is the default anyway.
 */
export function getBridge(): RescueBridge | null {
  const candidate = (globalThis as { __gdrivePdfRescueBridge?: RescueBridge }).__gdrivePdfRescueBridge;
  return candidate && typeof candidate === "object" ? candidate : null;
}

/**
 * Base64 encoding that does not depend on btoa's 8k-call stack limit.
 * Works on any Uint8Array and is ~5x faster than `String.fromCharCode(...bytes)`.
 */
export function bytesToBase64(bytes: Uint8Array): string {
  const alphabet = "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789+/";
  let output = "";
  const length = bytes.length;
  let index = 0;
  // Process 3 bytes -> 4 chars.
  for (; index + 2 < length; index += 3) {
    const chunk = (bytes[index]! << 16) | (bytes[index + 1]! << 8) | bytes[index + 2]!;
    output +=
      alphabet[(chunk >> 18) & 63]! +
      alphabet[(chunk >> 12) & 63]! +
      alphabet[(chunk >> 6) & 63]! +
      alphabet[chunk & 63]!;
  }
  const remaining = length - index;
  if (remaining === 1) {
    const chunk = bytes[index]! << 16;
    output += alphabet[(chunk >> 18) & 63]! + alphabet[(chunk >> 12) & 63]! + "==";
  } else if (remaining === 2) {
    const chunk = (bytes[index]! << 16) | (bytes[index + 1]! << 8);
    output +=
      alphabet[(chunk >> 18) & 63]! +
      alphabet[(chunk >> 12) & 63]! +
      alphabet[(chunk >> 6) & 63]! +
      "=";
  }
  return output;
}

/** Decode base64 to bytes without Buffer/atob quirks. */
export function base64ToBytes(base64: string): Uint8Array {
  const alphabet = "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789+/";
  const clean = base64.replace(/[^A-Za-z0-9+/]/g, "");
  const out = new Uint8Array(Math.floor((clean.length * 3) / 4));
  let outIndex = 0;
  for (let index = 0; index < clean.length; index += 4) {
    const a = alphabet.indexOf(clean[index] ?? "A");
    const b = alphabet.indexOf(clean[index + 1] ?? "A");
    const c = alphabet.indexOf(clean[index + 2] ?? "A");
    const d = alphabet.indexOf(clean[index + 3] ?? "A");
    const chunk = (a << 18) | (b << 12) | ((c & 63) << 6) | (d & 63);
    if (outIndex < out.length) out[outIndex++] = (chunk >> 16) & 255;
    if (outIndex < out.length) out[outIndex++] = (chunk >> 8) & 255;
    if (outIndex < out.length) out[outIndex++] = chunk & 255;
  }
  return out;
}
