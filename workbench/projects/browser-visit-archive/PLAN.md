# Initial plan — proposed, not owner-approved

This is a safety-bounded starting point, not a final product specification. The user said they may add requirements later, so format, browser, and capture policy remain open.

## Proposed safe MVP

1. **Visible session control:** an obvious Start / Pause / Stop control and capture indicator; no capture before explicit user action. Use only where the operator permits it.
2. **Separate event log from stored content:** write an event for each top-level document navigation and refresh. A second event for the same URL is still a second visit, even if its page bytes match an earlier capture.
3. **SPA-aware events:** record History API route changes and fragment changes as distinct events. Wait for the rendered page to settle before taking a snapshot. A URL change without a full document load is not a reason to miss the state.
4. **No-URL-change state:** browser navigation events cannot identify a new page if neither the URL nor document navigation changes. Offer a manual “Save this state” action first; any automatic DOM-change trigger must be opt-in, bounded, and tested to avoid saving every animation or keystroke.
5. **Offline formats:** choose between individual self-contained HTML files, a WARC/WACZ archive with a replay viewer, or both only after a small comparison. Keep a timeline/index that links each event to a snapshot. Content deduplication may save space, but must never erase the fact that a refresh or route event occurred.
6. **USB destination:** let the user explicitly select a destination on removable storage and visibly confirm successful export. Do not depend on the warnet browser profile, Downloads folder, cache, or extension storage surviving cleanup. If the browser cannot write to the selected drive under its normal permissions, stop rather than evade controls.
7. **Privacy defaults:** local-only storage; explicit domain exclusions; redact URL query values by default; never collect passwords, cookies, authentication headers, form values, or request bodies; skip sensitive/account pages by default; show a size limit and report partial captures.
8. **No host instrumentation:** no process injection, hidden service, browser-profile copying, debugger attachment without a clear user-facing action, or attempt to defeat security software. Powerful permissions must be visible and justified.

## Acceptance tests for a later prototype

Use a local test site with no personal data:

- Load `/alpha`, refresh `/alpha`, and verify two event rows and two version references exist.
- Change to `/beta` with `history.pushState()` and then change a fragment; verify each distinct route event is logged and a snapshot follows the rendered transition.
- Keep the same URL while changing a visible DOM panel; verify only a manual/explicitly configured snapshot is made, not an unbounded mutation stream.
- Revisit an unchanged page; verify event history remains distinct even if stored content is deduplicated.
- Export to a user-selected removable folder and verify the archive opens offline on a separate, clean profile.
- Verify excluded domains and sensitive-field patterns are not retained; verify the app creates no network upload.
- Test cancellation, interrupted export, full USB, duplicate filenames, and a browser restart; show partial failures truthfully.

## Decisions still open

- Which browser and OS are actually available? Windows/Chrome is only an assumption from the user's mention of Chrome/AppData.
- Does the warnet explicitly allow visible extensions or a portable browser/app from USB? If not, automated capture is out of scope there.
- Should the primary output be `.html`, WARC/WACZ, or both? How much storage is available?
- Should route/query/fragment details be recorded, and which URL parts must be redacted?
- Is the goal limited to public, non-authenticated browsing? Default proposal: yes.
- Should snapshots happen for every SPA route automatically, only on explicit save, or be configurable per domain?

## Decision gate

Do not select a framework, install a dependency, or build a recorder until the owner confirms the platform, allowed execution model, and content/privacy scope. The research document makes a provisional recommendation but does not resolve those owner decisions.
