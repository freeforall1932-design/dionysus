/**
 * Popup for the Chromium extension.
 *
 * The popup owns no engine code: it asks the *content script* — which runs in
 * the Drive page and already has the engine — to open the panel or to start a
 * run with a chosen quality preset. That keeps the popup tiny and means the
 * two surfaces can never disagree about how a rescue is configured.
 */

const statusNode = document.getElementById("gdpr-popup-status");

function setStatus(text, tone) {
  if (!statusNode) return;
  statusNode.textContent = text;
  if (tone) statusNode.setAttribute("data-tone", tone);
  else statusNode.removeAttribute("data-tone");
}

/** Send a message to the content script in the active tab. */
function sendToActiveTab(message, onError) {
  chrome.tabs.query({ active: true, currentWindow: true }, (tabs) => {
    const tab = Array.isArray(tabs) ? tabs[0] : null;
    if (!tab || typeof tab.id !== "number") {
      onError("No active tab.");
      return;
    }
    chrome.tabs.sendMessage(tab.id, message, (response) => {
      // Reading lastError is what stops Chrome from logging an unchecked error.
      const failure = chrome.runtime.lastError;
      if (failure) {
        onError("Open a Google Drive document preview, then try again.");
        return;
      }
      if (response && response.ok === false) {
        onError(response.error || "The rescue could not be started.");
        return;
      }
      window.close();
    });
  });
}

function openPanel() {
  sendToActiveTab({ type: "open-panel" }, setStatus);
}

function start(mode) {
  setStatus("Starting…");
  sendToActiveTab(
    {
      type: "start",
      options: {
        mode,
        imageFormat: "jpeg",
        imageQuality: mode === "hq" ? 0.9 : 0.85,
        text: "invisible",
      },
    },
    setStatus,
  );
}

document.getElementById("gdpr-popup-panel")?.addEventListener("click", openPanel);
document.getElementById("gdpr-popup-fast")?.addEventListener("click", () => start("fast"));
document.getElementById("gdpr-popup-hq")?.addEventListener("click", () => start("hq"));
