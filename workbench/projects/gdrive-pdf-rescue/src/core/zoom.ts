/**
 * Zoom control for high-quality re-renders.
 *
 * Zooming cannot change the *stored* resolution of Google's page raster — the
 * server-side render usually caps out — but re-rendering a page while it is on
 * screen makes the viewer swap in the sharpest raster it has. That is the only
 * honest use of zoom here, and the engine reports pages it could not sharpen as
 * "degraded" instead of pretending otherwise.
 *
 * Controls are matched by icon name, localised accessible label, and a few
 * known Google classes; anything unmatched falls back to keyboard shortcuts.
 */

import zoomLabels from "../config/zoom-labels.json";
import { sleep, throwIfAborted } from "./cancel";

type Direction = "in" | "out";

const SELECTORS = {
  in: [
    '[aria-label="Zoom in"]',
    '[aria-label*="Zoom in" i]',
    '[title*="Zoom in" i]',
    '[data-tooltip*="Zoom in" i]',
    "#zoomIn",
    ".zoom-in",
    '[class*="zoom-in" i]',
  ],
  out: [
    '[aria-label="Zoom out"]',
    '[aria-label*="Zoom out" i]',
    '[title*="Zoom out" i]',
    '[data-tooltip*="Zoom out" i]',
    "#zoomOut",
    ".zoom-out",
    '[class*="zoom-out" i]',
  ],
} as const;

const LABELS = zoomLabels as {
  zoom_in: Record<string, { exact: string[]; contains: string[] }>;
  zoom_out: Record<string, { exact: string[]; contains: string[] }>;
};

function localizedSets(direction: Direction) {
  const entries = direction === "in" ? LABELS.zoom_in : LABELS.zoom_out;
  const exact = new Set<string>();
  const contains: string[] = [];
  for (const entry of Object.values(entries)) {
    for (const value of entry.exact) if (value.trim()) exact.add(value.trim().toLocaleLowerCase());
    for (const value of entry.contains) if (value.trim()) contains.push(value.trim().toLocaleLowerCase());
  }
  contains.sort((a, b) => b.length - a.length);
  return { exact, contains };
}

const LOCALIZED = {
  in: localizedSets("in"),
  out: localizedSets("out"),
} as const;

function visible(element: HTMLElement): boolean {
  if (element.hidden || element.getAttribute("aria-hidden") === "true") return false;
  const style = getComputedStyle(element);
  if (style.display === "none" || style.visibility === "hidden") return false;
  if (/jsdom/i.test(navigator?.userAgent || "")) return true;
  return element.getClientRects().length > 0;
}

function labelOf(element: HTMLElement): string[] {
  return [
    element.getAttribute("aria-label"),
    element.getAttribute("title"),
    element.getAttribute("data-tooltip"),
    element.textContent,
  ]
    .filter((value): value is string => Boolean(value && value.trim()))
    .map((value) => value.trim().toLocaleLowerCase());
}

export function findZoomControl(direction: Direction, root: ParentNode | null = document): HTMLElement | null {
  if (!root || typeof root.querySelectorAll !== "function") return null;
  const scope = root;

  for (const selector of SELECTORS[direction]) {
    let matches: Element[] = [];
    try {
      matches = Array.from(scope.querySelectorAll(selector));
    } catch {
      continue; // an unsupported selector should not disable search
    }
    const usable = matches.find(
      (element): element is HTMLElement =>
        element instanceof HTMLElement &&
        visible(element) &&
        !(element as HTMLButtonElement).disabled &&
        element.getAttribute("aria-disabled") !== "true",
    );
    if (usable) return usable;
  }

  // Localised accessible names: scan clickable chrome once, not per language.
  const clickable = Array.from(
    scope.querySelectorAll("button, [role='button'], [role='menuitem'], a[href], [tabindex]"),
  ).filter((element): element is HTMLElement => element instanceof HTMLElement && visible(element));

  const { exact, contains } = LOCALIZED[direction];
  for (const element of clickable) {
    for (const label of labelOf(element)) {
      if (exact.has(label)) return element;
      if (contains.some((needle) => label.includes(needle))) return element;
    }
  }
  return null;
}

const KEY = { in: ["+", "=", "Add", "Equal"], out: ["-", "Subtract"] } as const;

/**
 * Fire a zoom command. Returns false when no control and no shortcut exists,
 * so callers can degrade to a normal capture instead of failing.
 */
export async function zoomStep(
  direction: Direction,
  options: { root?: ParentNode | null; delay?: number; signal?: AbortSignal } = {},
): Promise<boolean> {
  const { root = document, delay = 220, signal } = options;
  throwIfAborted(signal);

  const control = findZoomControl(direction, root);
  if (control) {
    control.click();
    await sleep(delay, signal);
    return true;
  }

  const target = (document.activeElement as HTMLElement | null) ?? document.body;
  if (!target) return false;
  // The Drive viewer keeps its shortcut handler on the scroll surface; the
  // standalone viewer uses document-level handlers. Dispatch to both.
  const surface = document.querySelector("[role='main']") ?? target;
  for (const key of KEY[direction]) {
    const event = new KeyboardEvent("keydown", {
      key,
      code: key === "+" ? "Equal" : key === "-" ? "Minus" : key,
      keyCode: key === "+" || key === "=" ? 187 : 189,
      bubbles: true,
      cancelable: true,
    } as KeyboardEventInit);
    (surface instanceof HTMLElement ? surface : target).dispatchEvent(event);
  }
  await sleep(delay, signal);
  return true;
}

export async function zoomIn(steps = 2, options: { root?: ParentNode | null; delay?: number; signal?: AbortSignal } = {}): Promise<number> {
  let applied = 0;
  for (let index = 0; index < steps; index += 1) {
    if (!(await zoomStep("in", options))) break;
    applied += 1;
  }
  return applied;
}

export async function zoomOut(
  steps = 2,
  options: { root?: ParentNode | null; delay?: number; signal?: AbortSignal } = {},
): Promise<number> {
  let applied = 0;
  for (let index = 0; index < steps; index += 1) {
    if (!(await zoomStep("out", options))) break;
    applied += 1;
  }
  return applied;
}
