// persist.js — settings that survive a reload, and named presets (backlog U-6/U-7).
//
// Store shape (one localStorage key, versioned so a schema change can migrate):
//
//   {
//     version: 1,
//     last:  { symbol, interval },
//     studies: [ { id, settings } ],          // what is on the chart
//     presets: { "<name>": [ {id,settings} ] }
//   }
//
// Everything here is defensive: a corrupt or foreign store is discarded rather
// than crashing the chart, and unknown study ids are dropped on load so a renamed
// indicator cannot wedge the UI.

const KEY = "indicator-engine.v1";

const empty = () => ({ version: 1, last: null, studies: [], presets: {} });
const isRecord = (value) => value !== null && typeof value === "object" && !Array.isArray(value);

function cleanStudies(value) {
  if (!Array.isArray(value)) return [];
  return value
    .filter((s) => isRecord(s) && typeof s.id === "string" && isRecord(s.settings))
    .map((s) => ({ id: s.id, settings: { ...s.settings } }));
}

function cleanPresets(value) {
  const presets = {};
  if (!isRecord(value)) return presets;
  for (const [name, studies] of Object.entries(value)) {
    if (!Array.isArray(studies)) continue;
    // defineProperty also handles a preset literally named "__proto__" without
    // invoking the legacy prototype setter on a normal object.
    Object.defineProperty(presets, name, {
      value: cleanStudies(studies), writable: true, enumerable: true, configurable: true,
    });
  }
  return presets;
}

function read() {
  try {
    const raw = localStorage.getItem(KEY);
    if (!raw) return empty();
    const doc = JSON.parse(raw);
    if (!isRecord(doc) || doc.version !== 1 || !Array.isArray(doc.studies)) return empty();
    return {
      version: 1,
      last: isRecord(doc.last) ? {
        symbol: typeof doc.last.symbol === "string" ? doc.last.symbol : null,
        interval: typeof doc.last.interval === "string" ? doc.last.interval : null,
      } : null,
      studies: cleanStudies(doc.studies),
      presets: cleanPresets(doc.presets),
    };
  } catch {
    return empty();
  }
}

function write(doc) {
  try {
    localStorage.setItem(KEY, JSON.stringify(doc));
    return true;
  } catch {
    return false;   // private mode / quota: the chart keeps working, unpersisted
  }
}

export function loadState() { return read(); }

/** Persist the current chart: which studies with which settings, plus the view. */
export function saveState({ symbol, interval, studies }) {
  const doc = read();
  doc.last = { symbol, interval };
  doc.studies = cleanStudies(studies);
  return write(doc);
}

export function clearState() {
  try { localStorage.removeItem(KEY); return true; } catch { return false; }
}

export function listPresets() {
  return Object.keys(read().presets).sort();
}

export function savePreset(name, studies) {
  if (typeof name !== "string" || !name.trim()) return false;
  const doc = read();
  Object.defineProperty(doc.presets, name.trim(), {
    value: cleanStudies(studies), writable: true, enumerable: true, configurable: true,
  });
  return write(doc);
}

export function loadPreset(name) {
  const doc = read();
  if (!Object.hasOwn(doc.presets, name) || !Array.isArray(doc.presets[name])) return null;
  return structuredClone(doc.presets[name]);
}

export function deletePreset(name) {
  const doc = read();
  if (!Object.hasOwn(doc.presets, name)) return false;
  delete doc.presets[name];
  return write(doc);
}

/** JSON in/out, so a layout can be shared or committed as a fixture. */
export function exportStudies(studies) {
  return JSON.stringify({ version: 1, studies: cleanStudies(studies) }, null, 2);
}

export function importStudies(text) {
  try {
    const doc = JSON.parse(text);
    if (!isRecord(doc) || !Array.isArray(doc.studies)) return null;
    return cleanStudies(doc.studies);
  } catch {
    return null;
  }
}
