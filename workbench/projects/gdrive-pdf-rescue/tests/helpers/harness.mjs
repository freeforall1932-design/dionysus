/**
 * Browser-shaped environment for the capture engine.
 *
 * The engine is compiled from TypeScript and then executed against a minimal DOM
 * (built from real HTML with htmlparser2 + domhandler) plus a canvas shim that
 * produces genuine JPEG bytes. That means the tests drive the *shipped* code path
 * — selector logic, plan building, seek/sweep, capture, assembly — without a
 * browser binary, which this environment does not have.
 */
import { build } from "esbuild";
import { parseDocument } from "htmlparser2";
import { Element, Text } from "domhandler";
import jpeg from "jpeg-js";

// ---------------------------------------------------------------- DOM adapter

const SVG_NS = new Set(["svg", "path", "g", "circle", "rect"]);

class FakeClassList {
  constructor(element) {
    this.element = element;
  }
  get _set() {
    return new Set(String(this.element.attribs.class || "").split(/\s+/).filter(Boolean));
  }
  _write(set) {
    this.element.attribs.class = [...set].join(" ");
  }
  contains(name) {
    return this._set.has(name);
  }
  add(...names) {
    const set = this._set;
    for (const name of names) set.add(name);
    this._write(set);
  }
  remove(...names) {
    const set = this._set;
    for (const name of names) set.delete(name);
    this._write(set);
  }
  toggle(name, force) {
    const has = this.contains(name);
    const next = force === undefined ? !has : force;
    if (next) this.add(name);
    else this.remove(name);
    return next;
  }
  get value() {
    return this.element.attribs.class || "";
  }
}

class FakeNode {
  constructor(name, owner) {
    this.name = name;
    this.ownerDocument = owner;
    this.parentElement = null;
    this.childNodes = [];
    this.listeners = new Map();
  }
  get children() {
    return this.childNodes.filter((node) => node instanceof FakeElement);
  }
  get parentNode() {
    return this.parentElement;
  }
  appendChild(node) {
    if (node.parentElement) node.parentElement.removeChild(node);
    node.parentElement = this;
    this.childNodes.push(node);
    return node;
  }
  removeChild(node) {
    const index = this.childNodes.indexOf(node);
    if (index >= 0) this.childNodes.splice(index, 1);
    node.parentElement = null;
    return node;
  }
  remove() {
    this.parentElement?.removeChild(this);
  }
  get textContent() {
    return this.childNodes.map((node) => node.textContent || "").join("");
  }
  set textContent(value) {
    this.childNodes = [];
    if (value !== "" && value !== null && value !== undefined) {
      this.appendChild(new FakeText(String(value), this.ownerDocument));
    }
  }
  addEventListener(type, handler) {
    const list = this.listeners.get(type) ?? [];
    list.push(handler);
    this.listeners.set(type, list);
  }
  removeEventListener(type, handler) {
    const list = this.listeners.get(type) ?? [];
    this.listeners.set(type, list.filter((entry) => entry !== handler));
  }
  dispatchEvent(event) {
    for (const handler of this.listeners.get(event.type) ?? []) handler(event);
    return !event.defaultPrevented;
  }
  click() {
    this.dispatchEvent({ type: "click", target: this, defaultPrevented: false });
  }
}

class FakeText extends FakeNode {
  constructor(value, owner) {
    super("#text", owner);
    this.value = value;
  }
  get textContent() {
    return this.value;
  }
  set textContent(value) {
    this.value = value;
  }
}

class FakeElement extends FakeNode {
  constructor(name, owner) {
    super(name, owner);
    this.localName = name.toLowerCase();
    this.namespaceURI = SVG_NS.has(this.localName) ? "http://www.w3.org/2000/svg" : "http://www.w3.org/1999/xhtml";
    this.attribs = {};
    this.style = new Proxy(
      {},
      {
        set: (target, key, value) => {
          target[key] = value;
          this._style = { ...target };
          return true;
        },
        get: (target, key) => target[key] ?? "",
      },
    );
    this._classes = new FakeClassList(this);
    this.scrollTop = 0;
    this._computed = null;
    this._rect = null;
  }

  get tagName() {
    return this.localName.toUpperCase();
  }
  get nodeName() {
    return this.tagName;
  }
  get nodeType() {
    return 1;
  }
  get classList() {
    return this._classes;
  }
  get className() {
    return this.attribs.class || "";
  }
  set className(value) {
    this.attribs.class = value;
  }
  get id() {
    return this.attribs.id || "";
  }
  set id(value) {
    this.attribs.id = value;
  }
  getAttribute(name) {
    return Object.hasOwn(this.attribs, name) ? this.attribs[name] : null;
  }
  setAttribute(name, value) {
    this.attribs[name] = String(value);
    if (name === "style") this._parseStyle();
    if (name === "class") this._classes = new FakeClassList(this);
  }
  removeAttribute(name) {
    delete this.attribs[name];
  }
  hasAttribute(name) {
    return Object.hasOwn(this.attribs, name);
  }

  _parseStyle() {
    const text = this.attribs.style || "";
    for (const declaration of text.split(";")) {
      const [rawKey, ...rest] = declaration.split(":");
      if (!rawKey || rest.length === 0) continue;
      const key = rawKey.trim().replace(/-([a-z])/g, (_, letter) => letter.toUpperCase());
      this.style[key] = rest.join(":").trim();
    }
  }

  get innerHTML() {
    return this.childNodes.map((node) => node.outerHTML ?? "").join("");
  }
  get outerHTML() {
    const attributes = Object.entries(this.attribs)
      .map(([key, value]) => ` ${key}="${String(value).replace(/"/g, "&quot;")}"`)
      .join("");
    return `<${this.localName}${attributes}>${this.innerHTML}</${this.localName}>`;
  }

  // ---- selectors ----------------------------------------------------------
  matches(selectorText) {
    return splitSelectorGroups(String(selectorText)).some((group) => matchesSelector(this, group));
  }

  closest(selectorText) {
    const groups = splitSelectorGroups(String(selectorText));
    let node = this;
    while (node) {
      if (node.matches && groups.some((group) => matchesSelector(node, group))) return node;
      node = node.parentElement;
    }
    return null;
  }

  querySelector(selectorText) {
    return this.querySelectorAll(selectorText)[0] ?? null;
  }

  get firstChild() {
    return this.childNodes[0] ?? null;
  }
  get lastChild() {
    return this.childNodes[this.childNodes.length - 1] ?? null;
  }
  get nextSibling() {
    const siblings = this.parentElement?.childNodes ?? [];
    const index = siblings.indexOf(this);
    return index >= 0 ? siblings[index + 1] ?? null : null;
  }
  get previousSibling() {
    const siblings = this.parentElement?.childNodes ?? [];
    const index = siblings.indexOf(this);
    return index > 0 ? siblings[index - 1] : null;
  }
  get isConnected() {
    let node = this;
    while (node.parentElement) node = node.parentElement;
    return node.localName === "html";
  }
  contains(other) {
    let node = other ?? null;
    while (node) {
      if (node === this) return true;
      node = node.parentElement;
    }
    return false;
  }
  insertBefore(node, reference) {
    const index = reference ? this.childNodes.indexOf(reference) : -1;
    if (index < 0) return this.appendChild(node);
    if (node.parentElement) node.parentElement.removeChild(node);
    node.parentElement = this;
    this.childNodes.splice(index, 0, node);
    return node;
  }

  querySelectorAll(selectorText) {
    const results = [];
    const groups = splitSelectorGroups(String(selectorText));
    const walk = (node) => {
      for (const child of node.children) {
        if (groups.some((group) => matchesSelector(child, group))) results.push(child);
        walk(child);
      }
    };
    walk(this);
    return results;
  }

  getBoundingClientRect() {
    const rect = this._rect?.() ?? { left: 0, top: 0, width: 0, height: 0 };
    return {
      left: rect.left ?? 0,
      top: rect.top ?? 0,
      width: rect.width ?? 0,
      height: rect.height ?? 0,
      right: (rect.left ?? 0) + (rect.width ?? 0),
      bottom: (rect.top ?? 0) + (rect.height ?? 0),
      x: rect.left ?? 0,
      y: rect.top ?? 0,
    };
  }

  getClientRects() {
    const rect = this.getBoundingClientRect();
    return rect.width > 0 || rect.height > 0 ? [rect] : [];
  }

  scrollIntoView() {
    this.scrollTop = 0;
  }
}

/** Split "a, b[role='x,y']" into groups without breaking inside [ ] or quotes. */
function splitSelectorGroups(text) {
  const groups = [];
  let buffer = "";
  let inBracket = false;
  let quote = null;
  for (const character of text) {
    if (quote) {
      buffer += character;
      if (character === quote) quote = null;
      continue;
    }
    if (character === "'" || character === '"') {
      quote = character;
      buffer += character;
      continue;
    }
    if (character === "[") inBracket = true;
    if (character === "]") inBracket = false;
    if (character === "," && !inBracket) {
      groups.push(buffer.trim());
      buffer = "";
      continue;
    }
    buffer += character;
  }
  if (buffer.trim()) groups.push(buffer.trim());
  return groups;
}

function parseCompound(text) {
  // Split a compound selector into its simple parts without breaking inside an
  // attribute selector, e.g. [role="main"] or [aria-label*="Page"].
  const parts = [];
  let buffer = "";
  let inBracket = false;
  for (let index = 0; index < text.length; index += 1) {
    const character = text[index];
    if (character === "[") inBracket = true;
    if (character === "]") inBracket = false;
    if (!inBracket && (character === "." || character === "#") && buffer) {
      parts.push(buffer);
      buffer = character;
      continue;
    }
    buffer += character;
  }
  if (buffer) parts.push(buffer);
  return parts;
}

function attributeMatches(element, body) {
  const caseInsensitive = /\s+i\s*$/.test(body);
  const clean = body.replace(/\s+i\s*$/, "").trim();
  const operator = clean.match(/^([^\s~^$*|=]+)\s*(?:([*^$~|]?=)\s*([\s\S]*))?$/);
  if (!operator) return false;
  const [, name, op, rawValue] = operator;
  const actual = element.getAttribute(name);
  if (rawValue === undefined) return actual !== null;
  if (actual === null) return false;
  const expected = rawValue.replace(/^["']|["']$/g, "");
  const a = caseInsensitive ? actual.toLowerCase() : actual;
  const b = caseInsensitive ? expected.toLowerCase() : expected;
  switch (op) {
    case "=":
      return a === b;
    case "*=":
      return b !== "" && a.includes(b);
    case "^=":
      return b !== "" && a.startsWith(b);
    case "$=":
      return b !== "" && a.endsWith(b);
    case "~=":
      return a.split(/\s+/).includes(b);
    case "|=":
      return a === b || a.startsWith(`${b}-`);
    default:
      return false;
  }
}

function matchSimple(element, token) {
  if (!token || token === "*") return true;
  if (token.startsWith("#")) return element.id === token.slice(1);
  if (token.startsWith(".")) return element.classList.contains(token.slice(1));
  if (token.startsWith("[")) return attributeMatches(element, token.slice(1, -1));
  if (token.includes(":")) {
    const base = token.slice(0, token.indexOf(":"));
    return base ? matchSimple(element, base) : true;
  }
  return element.localName === token.toLowerCase();
}

function matchCompound(element, text) {
  return parseCompound(text).every((part) => matchSimple(element, part));
}

/**
 * One selector group: descendant and direct-child combinators.
 * Evaluated right to left, which is how the browser does it.
 */
function matchesSelector(element, selectorText) {
  const text = String(selectorText).trim();
  if (!text) return false;
  const segments = splitSelectorGroups(text.replace(/\s*>\s*/g, " > "))
    .join(" ")
    .split(/\s+/)
    .filter(Boolean);
  let index = segments.length - 1;
  if (segments[index] === ">") index -= 1;
  if (!matchCompound(element, segments[index])) return false;

  let node = element;
  index -= 1;
  while (index >= 0) {
    const token = segments[index];
    if (token === ">") {
      index -= 1;
      const childToken = segments[index];
      if (!childToken) return false;
      const parent = node.parentElement;
      if (!parent || !matchCompound(parent, childToken)) return false;
      node = parent;
      index -= 1;
      continue;
    }
    // Descendant: walk up until something matches.
    let ancestor = node.parentElement;
    while (ancestor && !matchCompound(ancestor, token)) ancestor = ancestor.parentElement;
    if (!ancestor) return false;
    node = ancestor;
    index -= 1;
  }
  return true;
}

function convert(node, document_) {
  if (node.type === "text") {
    return new FakeText(node.data ?? "", document_);
  }
  if (node.type !== "tag" && node.type !== "script" && node.type !== "style") return null;
  const element = new FakeElement(node.name, document_);
  for (const [key, value] of Object.entries(node.attribs ?? {})) {
    element.attribs[key] = value;
  }
  if (element.attribs.style) element._parseStyle();
  if (element.localName === "input") {
    element.value = element.attribs.value ?? "";
    element.checked = Object.hasOwn(element.attribs, "checked");
    element.disabled = Object.hasOwn(element.attribs, "disabled");
    element.type = element.attribs.type ?? "text";
  }
  if (element.localName === "button") {
    element.disabled = Object.hasOwn(element.attribs, "disabled");
    element.type = element.attribs.type ?? "submit";
  }
  for (const child of node.children ?? []) {
    const converted = convert(child, document_);
    if (converted) element.appendChild(converted);
  }
  // A leaf tag with no element children but textual `data` is a text-only tag.
  if (element.childNodes.length === 0 && typeof node.data === "string" && node.data) {
    element.appendChild(new FakeText(node.data, document_));
  }
  return element;
}

// ------------------------------------------------------------- canvas shim

class FakeCanvasElement extends FakeElement {
  constructor(owner) {
    super("canvas", owner);
    this.width = 0;
    this.height = 0;
  }
  getContext() {
    const canvas = this;
    if (!this._ctx) {
      this._ctx = {
        canvas,
        fillStyle: "#ffffff",
        imageSmoothingEnabled: true,
        imageSmoothingQuality: "high",
        fillRect() {},
        drawImage() {},
        getImageData(_x, _y, width, height) {
          const data = new Uint8ClampedArray(width * height * 4).fill(255);
          return { data, width, height };
        },
      };
    }
    return this._ctx;
  }
  toDataURL(type = "image/png", quality = 0.92) {
    if (/png/.test(type)) {
      return "data:image/png;base64,iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mP8z8BQDwAEhQGAhKmMIQAAAABJRU5ErkJggg==";
    }
    const width = Math.max(4, this.width);
    const height = Math.max(4, this.height);
    const data = Buffer.alloc(width * height * 4);
    for (let y = 0; y < height; y += 1) {
      for (let x = 0; x < width; x += 1) {
        const offset = (y * width + x) * 4;
        const border = x < 2 || y < 2 || x >= width - 2 || y >= height - 2;
        data[offset] = border ? 200 : 246;
        data[offset + 1] = border ? 40 : 248;
        data[offset + 2] = border ? 40 : 253;
        data[offset + 3] = 255;
      }
    }
    const encoded = jpeg.encode({ data, width, height }, Math.round(Math.min(1, Math.max(0.1, quality)) * 100));
    return `data:image/jpeg;base64,${encoded.data.toString("base64")}`;
  }
}

// --------------------------------------------------------------- environment

export async function createDom(html) {
  const parsed = parseDocument(html, { decodeEntities: true });
  const document_ = {
    documentElement: null,
    body: null,
    head: null,
    readyState: "complete",
    title: "",
    activeElement: null,
    createElement(tag) {
      const name = String(tag).toLowerCase();
      const element = name === "canvas" ? new FakeCanvasElement(document_) : new FakeElement(name, document_);
      if (name === "img") {
        element.naturalWidth = 0;
        element.naturalHeight = 0;
        element.complete = true;
        let src = "";
        Object.defineProperty(element, "src", {
          get() {
            return src;
          },
          set(value) {
            src = value;
            // A synthetic raster: the test pre-registers its intrinsic size.
            const meta = document_.__imageMeta?.get(value);
            element.naturalWidth = meta?.width ?? 0;
            element.naturalHeight = meta?.height ?? 0;
            element._src = value;
          },
        });
        Object.defineProperty(element, "currentSrc", {
          get() {
            return src;
          },
        });
      }
      if (name === "input") {
        element.value = "";
        element.checked = false;
        element.disabled = false;
      }
      if (name === "button") element.disabled = false;
      return element;
    },
    createTextNode(value) {
      return new FakeText(String(value), document_);
    },
    getElementById(id) {
      return document_.querySelector(`#${id}`);
    },
    querySelector(selector) {
      return (document_.documentElement?.querySelector(selector)) ?? null;
    },
    querySelectorAll(selector) {
      return document_.documentElement?.querySelectorAll(selector) ?? [];
    },
    addEventListener() {},
    removeEventListener() {},
  };
  document_.documentElement = convert(parsed.children.find((node) => node.name === "html") ?? parsed, document_);
  if (!document_.documentElement) throw new Error("fixture has no <html>");
  document_.head = document_.documentElement.querySelector("head") ?? document_.createElement("head");
  document_.body = document_.documentElement.querySelector("body") ?? document_.createElement("body");
  document_.title = document_.head.querySelector("title")?.textContent ?? "";

  // Nested rect callbacks are set up by the scenario builder before capture.
  return document_;
}

/**
 * Install a DOM + browser globals into globalThis, compile the engine from
 * source, and hand back the module plus helpers to shape the viewer.
 */
export async function setupEngine({ html, url = "https://drive.google.com/file/d/abc123/view", imageMeta = new Map() }) {
  const document_ = await createDom(html);
  document_.__imageMeta = imageMeta;

  // The fixture's <img> tags were built from HTML attributes; give them the
  // intrinsic size and live `src` property a decoded page raster would have.
  for (const image of document_.querySelectorAll("img")) {
    const source = image.getAttribute("src") || "";
    const meta = imageMeta.get(source);
    Object.defineProperty(image, "src", {
      configurable: true,
      get: () => image.getAttribute("src") || "",
      set: (value) => image.setAttribute("src", value),
    });
    Object.defineProperty(image, "currentSrc", { configurable: true, get: () => image.getAttribute("src") || "" });
    image.naturalWidth = meta?.width ?? 0;
    image.naturalHeight = meta?.height ?? 0;
    image.complete = true;
    image.decode = () => Promise.resolve();
    image.scrollIntoView = () => {};
  }

  // Keep the real constructors before globals are replaced: other tests and
  // helpers in the same process still use them.
  const RealURL = globalThis.URL;
  const RealBlob = globalThis.Blob;
  const RealSetTimeout = globalThis.setTimeout;
  const RealClearTimeout = globalThis.clearTimeout;
  const location_ = new RealURL(url);
  const g = globalThis;

  const images = new Map();
  g.document = document_;
  g.location = location_;
  g.window = g;
  g.innerHeight = 1000;
  g.innerWidth = 1400;
  g.devicePixelRatio = 2;
  Object.defineProperty(g, "navigator", {
    value: { userAgent: "Mozilla/5.0 (X11; Linux x86_64) Chrome/120 Safari/537.36" },
    configurable: true,
    writable: true,
  });
  g.getComputedStyle = (element) => {
    const style = element?.attribs?.style ?? "";
    const declarations = {};
    for (const part of String(style).split(";")) {
      const [key, ...rest] = part.split(":");
      if (!key || rest.length === 0) continue;
      const camel = key.trim().replace(/-([a-z])/g, (_, letter) => letter.toUpperCase());
      declarations[camel] = rest.join(":").trim();
    }
    const overflowY = declarations.overflowY ?? declarations.overflow ?? "";
    return {
      ...declarations,
      overflowY,
      display: declarations.display ?? "block",
      visibility: declarations.visibility ?? "visible",
      transform: declarations.transform ?? "none",
      rotate: declarations.rotate ?? "none",
      getPropertyValue(name) {
        return declarations[name.replace(/-([a-z])/g, (_, letter) => letter.toUpperCase())] ?? "";
      },
    };
  };
  g.MutationObserver = class {
    observe() {}
    disconnect() {}
    takeRecords() {
      return [];
    }
  };
  g.Image = class {
    constructor() {
      this.naturalWidth = 0;
      this.naturalHeight = 0;
      this.complete = true;
    }
    set src(value) {
      const meta = images.get(value);
      this.naturalWidth = meta?.width ?? 0;
      this.naturalHeight = meta?.height ?? 0;
      this._src = value;
      setTimeout(() => this.onload?.(), 0);
    }
    get src() {
      return this._src;
    }
    decode() {
      return Promise.resolve();
    }
  };
  g.fetch = async (input) => {
    const key = typeof input === "string" ? input : input.url;
    const meta = images.get(key);
    if (!meta) throw new Error(`no fake response for ${key}`);
    return {
      ok: true,
      status: 200,
      blob: async () => ({ __image: meta }),
    };
  };
  g.createImageBitmap = async (blob) => {
    const meta = blob.__image;
    if (!meta) throw new Error("not an image blob");
    return { width: meta.width, height: meta.height, close() {} };
  };
  g.URL = class RescueURL extends RealURL {
    static createObjectURL(blob) {
      return createObjectURL(blob);
    }
    static revokeObjectURL(url) {
      /* blobs live until the page closes in the harness */
    }
  };
  const createObjectURL = ((original) => (blob) => {
    if (blob && typeof blob.arrayBuffer === "function") {
      globalThis.__lastSaved = { bytes: new Uint8Array(blob._bytes ?? []), type: blob.type };
    }
    return original(blob);
  })((blob) => {
    const id = `blob:https://drive.google.com/${Math.random().toString(36).slice(2)}`;
    if (blob?.__image) images.set(id, blob.__image);
    return id;
  });
  void (() => ({
    ...RealURL,
  }));
  g.AbortController = AbortController;
  g.DOMException = DOMException;
  g.HTMLImageElement = class HTMLImageElementFake extends FakeElement {
    constructor() {
      super("img", document_);
    }
  };
  g.HTMLElement = FakeElement;
  g.Element = FakeElement;
  g.Node = FakeNode;
  g.requestAnimationFrame = (callback) => setTimeout(() => callback(0), 0);
  // The engine's pacing delays only exist to let a real viewer paint. In the
  // harness the "paint" is synchronous, so timers resolve on the next tick: that
  // keeps assertions about ordering intact while making the suite fast, and it
  // never holds the test process open.
  g.setTimeout = (callback) => ({ __immediate: setImmediate(callback) });
  g.clearTimeout = (handle) => {
    if (handle && handle.__immediate) clearImmediate(handle.__immediate);
    else RealClearTimeout(handle);
  };
  g.chrome = undefined;
  // Capture anything the engine hands to the download transport so tests can
  // parse the produced PDF instead of trusting the return value.
  g.Blob = class extends RealBlob {
    constructor(parts, options) {
      super(parts, options);
      const arrays = (parts ?? []).filter((part) => part instanceof Uint8Array || part instanceof ArrayBuffer);
      const total = arrays.reduce((sum, part) => sum + (part.byteLength ?? part.length ?? 0), 0);
      const merged = new Uint8Array(total);
      let offset = 0;
      for (const part of arrays) {
        const view = part instanceof Uint8Array ? part : new Uint8Array(part);
        merged.set(view, offset);
        offset += view.byteLength;
      }
      this._bytes = merged;
    }
  };

  // `instanceof HTMLElement` checks in the engine need the fake to be the base
  // class of every fake element, which it is.

  const module = await importEngine();
  return { document: document_, location: location_, module, imageMeta: images, element: FakeElement };
}

let enginePromise = null;
async function importEngine() {
  if (!enginePromise) {
    enginePromise = (async () => {
      const result = await build({
        entryPoints: ["src/core/rescue.ts"],
        bundle: true,
        write: false,
        format: "esm",
        platform: "browser",
        target: "es2020",
        logLevel: "silent",
        define: { "process.env.NODE_ENV": '"production"' },
      });
      const code = result.outputFiles[0].text;
      const url = `data:text/javascript;base64,${Buffer.from(code).toString("base64")}`;
      return import(url);
    })();
  }
  return enginePromise;
}

export { FakeElement, FakeCanvasElement };
