// settings.js — the study settings dialog, generated from the indicator schema.
//
// The dialog is built with DOM APIs rather than HTML strings: saved settings and
// schema labels are data, not markup. This keeps imported/localStorage values
// from becoming elements or event handlers.

/** Rich input descriptors per indicator, layered over the bare defaults. */
const INPUT_META = {
  length: { title: "Length", type: "integer", min: 1, max: 400, step: 1 },
  fast: { title: "Fast length", type: "integer", min: 1, max: 200, step: 1 },
  slow: { title: "Slow length", type: "integer", min: 2, max: 400, step: 1 },
  signal: { title: "Signal length", type: "integer", min: 1, max: 100, step: 1 },
  mult: { title: "Multiplier", type: "float", min: 0.1, max: 10, step: 0.1 },
  smoothK: { title: "%K smoothing", type: "integer", min: 1, max: 50, step: 1 },
  smoothD: { title: "%D smoothing", type: "integer", min: 1, max: 50, step: 1 },
  conversion: { title: "Conversion (Tenkan)", type: "integer", min: 1, max: 200, step: 1 },
  base: { title: "Base (Kijun)", type: "integer", min: 1, max: 200, step: 1 },
  spanB: { title: "Span B", type: "integer", min: 1, max: 400, step: 1 },
  displacement: { title: "Displacement", type: "integer", min: 0, max: 200, step: 1 },
  source: { title: "Source", type: "enum", options: ["hlc3", "hlcc4"] },
};

export function inputsFor(id, def) {
  return Object.entries(def.defaults || {}).map(([key, value]) => {
    const meta = INPUT_META[key] ?? { title: key, type: typeof value === "number" ? "float" : "string" };
    return { id: key, value, ...meta };
  });
}

/**
 * Return only settings accepted by the study schema. Persisted JSON and imports
 * are untrusted: bad types fall back to defaults, numbers are bounded, and enum
 * values cannot escape the choices offered by the editor.
 */
export function normalizeSettings(def, settings) {
  const normalized = { ...def.defaults };
  if (!settings || typeof settings !== "object" || Array.isArray(settings)) return normalized;
  for (const input of inputsFor(def.label, def)) {
    if (!Object.hasOwn(settings, input.id)) continue;
    const value = settings[input.id];
    if (input.type === "enum") {
      if (input.options?.includes(value)) normalized[input.id] = value;
    } else if (input.type === "integer" || input.type === "float") {
      if (typeof value !== "number" || !Number.isFinite(value)) continue;
      const bounded = Math.min(input.max ?? Infinity, Math.max(input.min ?? -Infinity, value));
      normalized[input.id] = input.type === "integer" ? Math.round(bounded) : bounded;
    }
  }
  return normalized;
}

function button(label, className = "") {
  const node = document.createElement("button");
  node.textContent = label;
  if (className) node.className = className;
  return node;
}

/**
 * Open a modal editor for one indicator instance.
 * @param {object} args { def, settings, onApply, onRemove }
 */
export function openSettings({ def, settings, onApply, onRemove }) {
  closeSettings();
  const inputs = inputsFor(def.label, def).map((i) => ({ ...i, value: (settings || {})[i.id] ?? i.value }));

  const overlay = document.createElement("div");
  overlay.className = "modal-overlay";
  overlay.id = "settings-modal";
  const modal = document.createElement("div");
  modal.className = "modal";
  modal.setAttribute("role", "dialog");
  modal.setAttribute("aria-modal", "true");
  modal.setAttribute("aria-label", `${def.full} settings`);

  const header = document.createElement("header");
  const heading = document.createElement("h2");
  heading.textContent = def.full;
  const close = button("×", "x");
  close.dataset.close = "";
  close.setAttribute("aria-label", "close");
  header.append(heading, close);

  const body = document.createElement("div");
  body.className = "body";
  for (const input of inputs) body.append(field(input));

  const footer = document.createElement("footer");
  const remove = button("Remove study", "danger");
  remove.dataset.remove = "";
  const spacer = document.createElement("span");
  spacer.className = "spacer";
  const cancel = button("Cancel");
  cancel.dataset.close = "";
  const apply = button("Apply", "primary");
  apply.dataset.apply = "";
  footer.append(remove, spacer, cancel, apply);
  modal.append(header, body, footer);
  overlay.append(modal);
  document.body.append(overlay);

  overlay.addEventListener("click", (event) => {
    if (event.target === overlay || event.target.closest?.("[data-close]")) closeSettings();
    if (event.target.closest?.("[data-remove]")) { onRemove?.(); closeSettings(); }
    if (event.target.closest?.("[data-apply]")) {
      onApply(readValues(overlay, inputs));
      closeSettings();
    }
  });
  overlay.querySelector("input,select")?.focus();
  overlay.addEventListener("keydown", (event) => {
    if (event.key === "Escape") closeSettings();
    if (event.key === "Enter" && (event.target.tagName === "INPUT" || event.target.tagName === "SELECT")) {
      onApply(readValues(overlay, inputs));
      closeSettings();
    }
  });
}

function field(input) {
  const label = document.createElement("label");
  label.className = "field";
  const title = document.createElement("span");
  title.textContent = input.title;
  label.append(title);

  if (input.type === "enum") {
    const select = document.createElement("select");
    select.name = input.id;
    for (const value of input.options || []) {
      const option = document.createElement("option");
      option.value = value;
      option.textContent = value;
      option.selected = String(value) === String(input.value);
      select.append(option);
    }
    label.append(select);
    return label;
  }

  const control = document.createElement("input");
  control.name = input.id;
  control.type = "number";
  control.value = String(input.value ?? "");
  if (input.min !== undefined) control.min = String(input.min);
  if (input.max !== undefined) control.max = String(input.max);
  control.step = String(input.step ?? (input.type === "integer" ? 1 : 0.1));
  const kind = document.createElement("em");
  kind.textContent = input.type;
  label.append(control, kind);
  return label;
}

function readValues(overlay, inputs) {
  const out = {};
  const controls = [...overlay.querySelectorAll("[name]")];
  for (const input of inputs) {
    const el = controls.find((node) => node.name === input.id);
    if (!el) continue;
    if (input.type === "integer") {
      const value = Math.round(Number(el.value));
      out[input.id] = Number.isFinite(value) ? Math.min(input.max ?? Infinity, Math.max(input.min ?? -Infinity, value)) : input.value;
    } else if (input.type === "float") {
      const value = Number(el.value);
      out[input.id] = Number.isFinite(value) ? Math.min(input.max ?? Infinity, Math.max(input.min ?? -Infinity, value)) : input.value;
    } else {
      out[input.id] = el.value;
    }
  }
  return out;
}

export function closeSettings() {
  document.getElementById("settings-modal")?.remove();
}
