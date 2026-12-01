// settings.js — the study settings dialog, generated from the indicator schema.
//
// This is the Path-B feature you asked to rebuild instead of licence: TradingView's
// dialog is proprietary; the *idea* (a modal built from an input schema) is not.
// Ours reads INDICATORS[id].inputs, so adding an input to an indicator adds a
// control here with no extra code — and the same schema can later drive probes
// and specs (schemas/spec.schema.json has the matching shape).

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
  return Object.entries(def.defaults).map(([key, value]) => {
    const meta = INPUT_META[key] ?? { title: key, type: typeof value === "number" ? "float" : "string" };
    return { id: key, value, ...meta };
  });
}

/**
 * Open a modal editor for one indicator instance.
 * @param {object} args { def, settings, onApply, onReset, onRemove }
 */
export function openSettings({ def, settings, onApply, onRemove }) {
  closeSettings();
  const inputs = inputsFor(def.label, def).map((i) => ({ ...i, value: settings[i.id] ?? i.value }));

  const overlay = document.createElement("div");
  overlay.className = "modal-overlay";
  overlay.id = "settings-modal";
  overlay.innerHTML = `
    <div class="modal" role="dialog" aria-modal="true" aria-label="${def.full} settings">
      <header>
        <h2>${def.full}</h2>
        <button class="x" data-close aria-label="close">×</button>
      </header>
      <div class="body">
        ${inputs.map((i) => field(i)).join("")}
      </div>
      <footer>
        <button data-remove class="danger">Remove study</button>
        <span class="spacer"></span>
        <button data-close>Cancel</button>
        <button data-apply class="primary">Apply</button>
      </footer>
    </div>`;

  document.body.appendChild(overlay);
  overlay.addEventListener("click", (e) => {
    if (e.target === overlay || e.target.closest("[data-close]")) closeSettings();
    if (e.target.closest("[data-remove]")) { onRemove(); closeSettings(); }
    if (e.target.closest("[data-apply]")) {
      onApply(readValues(overlay, inputs));
      closeSettings();
    }
  });
  overlay.querySelector("input,select")?.focus();
  overlay.addEventListener("keydown", (e) => {
    if (e.key === "Escape") closeSettings();
    if (e.key === "Enter" && (e.target.tagName === "INPUT" || e.target.tagName === "SELECT")) {
      onApply(readValues(overlay, inputs));
      closeSettings();
    }
  });
}

function field(i) {
  if (i.type === "enum") {
    return `<label class="field"><span>${i.title}</span>
      <select name="${i.id}">${i.options.map((o) => `<option ${o === i.value ? "selected" : ""}>${o}</option>`).join("")}</select>
    </label>`;
  }
  const kind = i.type === "integer" ? "number" : "number";
  return `<label class="field"><span>${i.title}</span>
    <input name="${i.id}" type="${kind}" value="${i.value}"
      ${i.min !== undefined ? `min="${i.min}"` : ""} ${i.max !== undefined ? `max="${i.max}"` : ""}
      step="${i.step ?? (i.type === "integer" ? 1 : 0.1)}">
    <em>${i.type}</em>
  </label>`;
}

function readValues(overlay, inputs) {
  const out = {};
  for (const i of inputs) {
    const el = overlay.querySelector(`[name="${i.id}"]`);
    if (!el) continue;
    if (i.type === "integer") {
      const v = Math.round(Number(el.value));
      out[i.id] = Number.isFinite(v) ? Math.min(i.max ?? Infinity, Math.max(i.min ?? -Infinity, v)) : i.value;
    } else if (i.type === "float") {
      const v = Number(el.value);
      out[i.id] = Number.isFinite(v) ? Math.min(i.max ?? Infinity, Math.max(i.min ?? -Infinity, v)) : i.value;
    } else {
      out[i.id] = el.value;
    }
  }
  return out;
}

export function closeSettings() {
  document.getElementById("settings-modal")?.remove();
}
