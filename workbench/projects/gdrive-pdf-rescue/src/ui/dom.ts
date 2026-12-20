/**
 * Small DOM helpers shared by the UI modules: element creation with attributes,
 * safe text (never innerHTML with viewer content), and idempotent style injection.
 */

import { CSS, STYLE_ID } from "./styles";

export function ensureStyles(doc: Document = document): void {
  if (doc.getElementById(STYLE_ID)) return;
  const style = doc.createElement("style");
  style.id = STYLE_ID;
  // Trusted Types: Google's policy allows text nodes, but be explicit and fall
  // back rather than throwing when a strict policy blocks the assignment.
  try {
    style.textContent = CSS;
  } catch {
    return;
  }
  (doc.head || doc.documentElement).appendChild(style);
}

type AttributeMap = Record<string, string | number | boolean | null | undefined>;

export function el<K extends keyof HTMLElementTagNameMap>(
  tag: K,
  attributes: AttributeMap = {},
  children: Array<Node | string | null | undefined> = [],
  doc: Document = document,
): HTMLElementTagNameMap[K] {
  const node = doc.createElement(tag);
  for (const [key, value] of Object.entries(attributes)) {
    if (value === null || value === undefined || value === false) continue;
    if (key === "text") {
      node.textContent = String(value);
      continue;
    }
    if (key === "class") {
      node.className = String(value);
      continue;
    }
    node.setAttribute(key, value === true ? "" : String(value));
  }
  for (const child of children) {
    if (child === null || child === undefined) continue;
    node.appendChild(typeof child === "string" ? doc.createTextNode(child) : child);
  }
  return node;
}

export function removeById(id: string, doc: Document = document): void {
  doc.getElementById(id)?.remove();
}

/** Clipboard with a fallback for WebViews that reject the async API. */
export async function copyText(text: string): Promise<boolean> {
  try {
    if (navigator.clipboard?.writeText) {
      await navigator.clipboard.writeText(text);
      return true;
    }
  } catch {
    /* fall through */
  }
  try {
    const area = document.createElement("textarea");
    area.value = text;
    area.setAttribute("readonly", "");
    area.style.position = "fixed";
    area.style.opacity = "0";
    document.body.appendChild(area);
    area.select();
    const ok = document.execCommand("copy");
    area.remove();
    return ok;
  } catch {
    return false;
  }
}
