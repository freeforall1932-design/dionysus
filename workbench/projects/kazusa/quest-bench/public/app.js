const $ = (selector) => document.querySelector(selector);
let state;
let toastTimer;

const escapeHtml = (value) => String(value ?? "").replace(/[&<>"']/g, (character) => ({
  "&": "&amp;",
  "<": "&lt;",
  ">": "&gt;",
  '"': "&quot;",
  "'": "&#39;",
}[character]));

async function api(path, options = {}) {
  const response = await fetch(path, {
    ...options,
    headers: { "content-type": "application/json", ...options.headers },
  });
  const data = await response.json();
  if (!response.ok) throw new Error(data.error ?? `Request failed (${response.status})`);
  return data;
}

function toast(message, error = false) {
  const element = $("#toast");
  element.textContent = message;
  element.classList.toggle("error", error);
  element.classList.add("show");
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => element.classList.remove("show"), 3500);
}

function setTab(name) {
  document.querySelectorAll("[data-tab]").forEach((button) => {
    button.classList.toggle("active", button.dataset.tab === name);
  });
  for (const panel of ["quest", "log", "tests"]) {
    $(`#panel-${panel}`).hidden = panel !== name;
  }
  void recordEvent({ type: "ui.tab", message: `Opened ${name} tab` });
}

function objectiveInstructions(objective) {
  return `<details><summary>Step instructions</summary><p>${escapeHtml(objective.instruction)}</p></details>`;
}

function renderQuest() {
  const quest = state.quests[0];
  if (!quest) return;
  const evaluation = quest.evaluation;
  const next = evaluation.objectives.find((objective) => objective.status !== "passed");
  $("#quest-content").innerHTML = `
    <details class="quest-card" open>
      <summary>
        <span class="eyebrow">AUTHORED TEST QUEST</span>
        <h2>${escapeHtml(quest.title)}</h2>
        <span class="summary-line">Click to show or hide instructions</span>
      </summary>
      <p class="quest-intro">${escapeHtml(quest.summary)}</p>
      <progress class="progress-track" max="${evaluation.total}" value="${evaluation.passedCount}" aria-label="${evaluation.passedCount} of ${evaluation.total} objectives passed"></progress>
      <p><strong>${evaluation.passedCount}/${evaluation.total}</strong> test-list items passed · <span class="status ${evaluation.status}">${escapeHtml(evaluation.status.replace("_", " "))}</span></p>
      ${next ? `<p class="next-step"><strong>Next:</strong> ${escapeHtml(next.label)}<br>${escapeHtml(next.instruction)}</p>` : `<p class="next-step"><strong>Quest passed.</strong> Export the action log as evidence.</p>`}
      <ol class="objective-list">
        ${evaluation.objectives.map((objective) => `
          <li class="${objective.status}">
            <strong>${escapeHtml(objective.label)}</strong> · ${objective.status === "passed" ? "passed" : "pending"}
            ${objectiveInstructions(objective)}
          </li>`).join("")}
      </ol>
    </details>
    <section class="action-builder">
      <h2>Quick record</h2>
      <p>These buttons record the corresponding test action through the same logger as the form.</p>
      <div class="quick-actions">
        ${quest.objectives.map((objective) => `<button data-quick-action data-type="${escapeHtml(objective.action)}" data-target="${escapeHtml(objective.target)}">Log: ${escapeHtml(objective.label)}</button>`).join("")}
      </div>
    </section>`;
}

function renderLog() {
  const events = state.events ?? state.log;
  $("#event-count").textContent = state.eventCount ?? events.length;
  $("#action-count").textContent = state.actionCount;
  if (!events.length) {
    $("#log-content").innerHTML = `<p class="empty">No events logged yet. Use the quest UI or submit an event through the API.</p>`;
    return;
  }
  const objectives = state.quests.flatMap((quest) => quest.objectives);
  $("#log-content").innerHTML = `<ol class="log-list">${[...events].reverse().map((entry) => {
    const isAction = entry.kind === "action" || (!entry.kind && ["talk", "visit", "custom"].includes(entry.type));
    const matches = isAction
      ? objectives.filter((objective) => objective.action === entry.type && objective.target === entry.target)
      : [];
    const payload = entry.payload === undefined ? "" : `<p class="log-message">${escapeHtml(JSON.stringify(entry.payload))}</p>`;
    return `<li class="log-entry">
      <span class="log-sequence">#${entry.sequence + 1} · ${escapeHtml(entry.id)}</span>
      <div>
        <h3>${escapeHtml(entry.type)}${entry.kind === "event" ? " · event" : ""}</h3>
        ${entry.target ? `<div class="log-target">${escapeHtml(entry.target)}</div>` : ""}
        ${entry.message ? `<p class="log-message">${escapeHtml(entry.message)}</p>` : ""}
        ${entry.task ? `<p class="log-message"><strong>Task:</strong> ${escapeHtml(entry.task)}</p>` : ""}
        ${entry.details ? `<p class="log-message">${escapeHtml(entry.details)}</p>` : ""}
        ${payload}
        ${matches.length ? `<p class="match-note">Objective match: ${escapeHtml(matches.map((match) => match.id).join(", "))} (order checked in Test list)</p>` : ""}
      </div>
      <div><time datetime="${escapeHtml(entry.at)}">${escapeHtml(entry.at)}</time><div class="log-source">${escapeHtml(entry.kind ?? "action")} · actor: ${escapeHtml(entry.actor)} · source: ${escapeHtml(entry.source)}</div></div>
    </li>`;
  }).join("")}</ol>`;
}

function renderTests() {
  const quest = state.quests[0];
  if (!quest) return;
  const evaluation = quest.evaluation;
  $("#tests-content").innerHTML = `
    <div class="result-banner ${evaluation.status}">
      <strong>${evaluation.status === "passed" ? "Action test list satisfied" : "Action test in progress"}</strong>
      <p>${evaluation.passedCount} of ${evaluation.total} objectives passed.${evaluation.nextObjectiveId ? ` Next: ${escapeHtml(evaluation.objectives.find((objective) => objective.id === evaluation.nextObjectiveId)?.label ?? "")}.` : ""}</p>
    </div>
    <ol class="test-list">
      ${evaluation.objectives.map((objective) => `<li class="test-card ${objective.status}">
        <header><strong>${escapeHtml(objective.label)}</strong><span class="status">${objective.status}</span></header>
        <p>${objective.status === "passed" ? `Evidence: ${objective.evidence.map((item) => escapeHtml(item.id)).join(", ")}` : `Not yet satisfied. ${escapeHtml(objective.instruction)}`}</p>
        ${objectiveInstructions(objective)}
      </li>`).join("")}
    </ol>`;
}

function render() {
  if (!state) return;
  $("#source-badge").textContent = `${state.source.name} · ${state.source.tag} · ${state.source.commit.slice(0, 7)}`;
  renderQuest();
  renderLog();
  renderTests();
}

async function record(action) {
  try {
    const result = await api("/api/actions", { method: "POST", body: JSON.stringify(action) });
    state = result.state;
    render();
    toast(`Logged ${result.entry.id}: ${result.entry.type}${result.entry.target ? ` → ${result.entry.target}` : ""}`);
  } catch (error) {
    toast(error.message, true);
  }
}

async function recordEvent(event) {
  try {
    const result = await api("/api/events", {
      method: "POST",
      body: JSON.stringify({ source: "ui", actor: "user", ...event }),
    });
    state = result.state;
    renderLog();
  } catch (error) {
    toast(error.message, true);
  }
}

document.addEventListener("click", (event) => {
  const target = event.target instanceof Element ? event.target : null;
  const tab = target?.closest("[data-tab]");
  if (tab) setTab(tab.dataset.tab);
  const quick = target?.closest("[data-quick-action]");
  if (quick) record({ type: quick.dataset.type, target: quick.dataset.target, details: "Recorded from quest quick action", source: "ui" });
  if (target?.closest("#reset-log")) {
    if (window.confirm("Clear the complete event log and every test result?")) {
      api("/api/reset", { method: "POST", body: "{}" }).then((result) => {
        state = result.state;
        render();
        toast("Event log reset");
      }).catch((error) => toast(error.message, true));
    }
  }
  if (target?.closest("#export-log")) {
    void recordEvent({ type: "ui.export", message: "Exported event log" })
      .then(() => window.location.assign("/api/export"));
  }
});

$("#action-form").addEventListener("submit", (event) => {
  event.preventDefault();
  const type = $("#action-type").value;
  const target = $("#action-target").value.trim();
  const details = $("#action-details").value.trim();
  if (type !== "custom" && !target) {
    toast("Enter a target ID or name for talk/visit actions.", true);
    return;
  }
  record({ type, ...(target ? { target } : {}), ...(details ? { details } : {}), source: "ui" });
  event.currentTarget.reset();
});

api("/api/state").then((data) => {
  state = data;
  render();
}).catch((error) => toast(error.message, true));
