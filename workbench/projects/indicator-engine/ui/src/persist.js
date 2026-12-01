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

function read() {
  try {
    const raw = localStorage.getItem(KEY);
    if (!raw) return empty();
    const doc = JSON.parse(raw);
    if (!doc || doc.version !== 1 || !Array.isArray(doc.studies)) return empty();
    return {
      version: 1,
      last: doc.last ?? null,
      studies: doc.studies.filter((s) => s && typeof s.id === "string" && s.settings && typeof s.settings === "object"),
      presets: doc.presets && typeof doc.presets === "object" ? doc.presets : {},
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
  doc.studies = studies.map((s) => ({ id: s.id, settings: { ...s.settings } }));
  return write(doc);
}

export function clearState() {
  try { localStorage.removeItem(KEY); return true; } catch { return false; }
}

export function listPresets() {
  return Object.keys(read().presets).sort();
}

export function savePreset(name, studies) {
  if (!name || !name.trim()) return false;
  const doc = read();
  doc.presets[name.trim()] = studies.map((s) => ({ id: s.id, settings: { ...s.settings } }));
  return write(doc);
}

export function loadPreset(name) {
  const doc = read();
  return doc.presets[name] ? structuredClone(doc.presets[name]) : null;
}

export function deletePreset(name) {
  const doc = read();
  if (!doc.presets[name]) return false;
  delete doc.presets[name];
  return write(doc);
}

/** JSON in/out, so a layout can be shared or committed as a fixture. */
export function exportStudies(studies) {
  return JSON.stringify({ version: 1, studies: studies.map((s) => ({ id: s.id, settings: s.settings })) }, null, 2);
}

export function importStudies(text) {
  try {
    const doc = JSON.parse(text);
    if (!doc || !Array.isArray(doc.studies)) return null;
    return doc.studies
      .filter((s) => s && typeof s.id === "string" && s.settings && typeof s.settings === "object")
      .map((s) => ({ id: s.id, settings: { ...s.settings } }));
  } catch {
    return null;
  }
}
