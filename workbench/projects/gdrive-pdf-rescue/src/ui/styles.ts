/**
 * All styling lives in one exported CSS string, injected as a single <style>
 * node with a unique id. Inline styles per element (what the older scripts did)
 * bloats every node and cannot express :hover, so this keeps the UI honest and
 * the bundle small.
 */

export const STYLE_ID = "gdrive-pdf-rescue-styles";

export const CSS = String.raw`
.gdpr-root {
  --gdpr-bg: #ffffff;
  --gdpr-fg: #202124;
  --gdpr-muted: #5f6368;
  --gdpr-line: #dadce0;
  --gdpr-accent: #0b57d0;
  --gdpr-accent-fg: #ffffff;
  --gdpr-warn: #b06000;
  --gdpr-danger: #b3261e;
  position: fixed;
  z-index: 2147483646;
  font-family: Roboto, system-ui, -apple-system, "Segoe UI", sans-serif;
  font-size: 13px;
  line-height: 1.45;
  color: var(--gdpr-fg);
  right: 16px;
  bottom: 16px;
  display: flex;
  flex-direction: column;
  align-items: flex-end;
  gap: 10px;
  max-width: calc(100vw - 32px);
}
@media (prefers-color-scheme: dark) {
  .gdpr-root {
    --gdpr-bg: #1f1f1f;
    --gdpr-fg: #e8eaed;
    --gdpr-muted: #9aa0a6;
    --gdpr-line: #3c4043;
    --gdpr-accent: #8ab4f8;
    --gdpr-accent-fg: #202124;
  }
}
.gdpr-button {
  display: inline-flex;
  align-items: center;
  gap: 8px;
  padding: 10px 16px;
  border: 0;
  border-radius: 999px;
  background: var(--gdpr-accent);
  color: var(--gdpr-accent-fg);
  font: inherit;
  font-weight: 600;
  cursor: pointer;
  box-shadow: 0 4px 18px rgba(0, 0, 0, 0.28);
  min-height: 44px; /* Android tap target */
}
.gdpr-button[disabled] { opacity: 0.55; cursor: default; }
.gdpr-button:focus-visible { outline: 3px solid var(--gdpr-accent); outline-offset: 3px; }
.gdpr-button--ghost {
  background: transparent;
  color: var(--gdpr-fg);
  border: 1px solid var(--gdpr-line);
  box-shadow: none;
  min-height: 36px;
  padding: 6px 12px;
  font-weight: 500;
}
.gdpr-panel {
  width: min(340px, calc(100vw - 32px));
  max-height: min(78vh, 620px);
  overflow-y: auto;
  background: var(--gdpr-bg);
  border: 1px solid var(--gdpr-line);
  border-radius: 16px;
  box-shadow: 0 12px 40px rgba(0, 0, 0, 0.32);
  padding: 14px 16px 16px;
}
.gdpr-panel[hidden] { display: none; }
.gdpr-title { font-size: 14px; font-weight: 700; margin: 0 0 2px; }
.gdpr-sub { color: var(--gdpr-muted); font-size: 12px; margin: 0 0 12px; }
.gdpr-field { display: flex; flex-direction: column; gap: 4px; margin-bottom: 10px; }
.gdpr-field > label { font-weight: 600; font-size: 12px; }
.gdpr-field small { color: var(--gdpr-muted); font-size: 11px; }
.gdpr-row { display: flex; gap: 8px; }
.gdpr-row > .gdpr-field { flex: 1; }
.gdpr-panel select,
.gdpr-panel input[type="number"],
.gdpr-panel input[type="text"] {
  width: 100%;
  padding: 8px 10px;
  border: 1px solid var(--gdpr-line);
  border-radius: 8px;
  background: var(--gdpr-bg);
  color: var(--gdpr-fg);
  font: inherit;
  min-height: 40px;
  box-sizing: border-box;
}
.gdpr-check { display: flex; gap: 8px; align-items: flex-start; margin: 0 0 8px; }
.gdpr-check input { margin-top: 3px; width: 16px; height: 16px; }
.gdpr-actions { display: flex; gap: 8px; margin-top: 14px; }
.gdpr-actions .gdpr-button { flex: 1; justify-content: center; }
.gdpr-status { font-size: 12px; color: var(--gdpr-muted); margin: 0 0 10px; }
.gdpr-error { color: var(--gdpr-danger); font-size: 12px; margin: 8px 0 0; }
.gdpr-hint { color: var(--gdpr-warn); font-size: 11px; margin: 8px 0 0; }
.gdpr-progress {
  position: fixed;
  inset: auto 0 0 0;
  z-index: 2147483645;
  background: var(--gdpr-bg);
  color: var(--gdpr-fg);
  border-top: 1px solid var(--gdpr-line);
  box-shadow: 0 -6px 24px rgba(0, 0, 0, 0.25);
  padding: 14px 18px calc(14px + env(safe-area-inset-bottom, 0px));
  font-family: Roboto, system-ui, -apple-system, "Segoe UI", sans-serif;
  font-size: 13px;
}
.gdpr-progress[hidden] { display: none; }
.gdpr-progress-head { display: flex; align-items: center; gap: 10px; margin-bottom: 8px; }
.gdpr-progress-text { flex: 1; font-weight: 600; }
.gdpr-bar { height: 6px; border-radius: 999px; background: var(--gdpr-line); overflow: hidden; }
.gdpr-bar > i { display: block; height: 100%; width: 0; background: var(--gdpr-accent); transition: width 160ms linear; }
.gdpr-progress-detail { color: var(--gdpr-muted); font-size: 12px; margin-top: 6px; }
.gdpr-progress--error .gdpr-bar > i { background: var(--gdpr-danger); }
.gdpr-toast {
  position: fixed;
  left: 50%;
  bottom: 84px;
  transform: translateX(-50%);
  z-index: 2147483647;
  background: #202124;
  color: #fff;
  padding: 10px 16px;
  border-radius: 999px;
  font-family: Roboto, system-ui, sans-serif;
  font-size: 13px;
  box-shadow: 0 6px 22px rgba(0, 0, 0, 0.35);
  max-width: calc(100vw - 40px);
}
.gdpr-toast[hidden] { display: none; }
`;
