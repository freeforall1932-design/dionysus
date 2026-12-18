# Browser Visit Archive

**Status:** research/design scaffold only (2026-12-13); no executable or browser extension has been implemented.

## Goal

Explore a transparent, user-controlled way to save selected pages from browsing on a machine the user is authorized to use, keep the archive on a USB drive, and revisit it offline at home. The requested behaviors to investigate are:

- a record for each full-page load and refresh, including repeated visits to the same URL;
- separate records for client-side route changes in single-page apps (SPAs), even when the browser does not perform a full load;
- offline page snapshots, preferably ordinary HTML where practical;
- visible, intentional export to removable storage.

See [PLAN.md](PLAN.md) for a proposed safe MVP and [RESEARCH_2026-12-13.md](RESEARCH_2026-12-13.md) for the GitHub survey.

## Non-negotiable safety and privacy boundaries

- Recording must be visible and explicitly enabled by the user. No hidden logger, stealth mode, endpoint-detection evasion, bypass of kiosk/extension restrictions, or persistence on a rental PC.
- Use only on a device and browser where the venue permits the tool. If extensions or portable apps are blocked, do not work around that restriction; use a permitted manual save workflow or a device you own.
- Do not copy an entire rented-PC browser profile or collect cookies, passwords, authentication headers, form submissions, or raw POST bodies. Those stores can contain account/session data and are not a reliable website archive.
- Default to excluding sign-in, banking, payment, private-message, and other sensitive pages. A page snapshot can itself contain private account data even if no password is collected.
- Keep data local; make the destination explicit; do not silently upload captures. Treat exported pages as sensitive and keep them out of this Git repository.

## Current recommendation

Start with an allowed, visible test of [**SingleFile for Chrome (MV3)**](https://github.com/gildas-lormeau/SingleFile-MV3) on a harmless public page. Its parent project documents auto-save after each page load and emits self-contained HTML. It is the simplest match for ordinary offline reading, but it is not a complete navigation log and does not establish that SPA route changes are captured as separate versions. For complex pages with many network resources, evaluate [**ArchiveWeb.page**](https://github.com/webrecorder/archiveweb.page) as a user-started recording session and export its archive before leaving the machine. Neither is a reason to bypass a venue policy.

The cache-copy approach is not recommended: browser cache is temporary resource storage, not a complete, versioned record of the rendered page. A copied profile can expose substantially more sensitive data than the cache. See the research document for evidence and alternatives.

## Next step

Before implementation, confirm the target browser/OS and whether a visible extension or portable browser is allowed at the warnet. If not, the project should stop at manual, permitted export. Any prototype should first run against a local synthetic site on an owned machine, not against a rental PC or a logged-in account.
