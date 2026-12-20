/**
 * Console entry point.
 *
 * Self-contained (jsPDF is bundled) so it can be pasted into DevTools with no
 * `@require` step, no CDN fetch and no Trusted Types error — the failure mode that
 * drove three of the source projects to invent script-injection workarounds.
 */

import * as core from "./core/rescue";
import { fetchRawPdf } from "./core/preflight";
import { attachUi, exposeGlobal, openPanel } from "./host/ui-host";
import { saveBytes } from "./core/output";

function main(): void {
  const api = {
    ...core,
    fetchRawPdf,
    saveBytes,
    /** Open the on-page panel (same UI as the userscript). */
    ui: () => openPanel(),
    help() {
      // eslint-disable-next-line no-console
      console.info(
        "%cgdrive-pdf-rescue",
        "font-weight:700",
        "\n  __gdrivePdfRescue.ui()                     open the panel" +
          "\n  __gdrivePdfRescue.downloadPDF({...})       run headless" +
          "\n  __gdrivePdfRescue.inspectViewer()          what the engine sees" +
          "\n  __gdrivePdfRescue.fetchRawPdf(url)         grab a direct export" +
          "\nDocs: workbench/projects/gdrive-pdf-rescue/README.md",
      );
    },
  };
  exposeGlobal("__gdrivePdfRescue", api);
  api.help();
  try {
    attachUi({ watch: true });
  } catch (error) {
    // eslint-disable-next-line no-console
    console.warn("[gdrive-pdf-rescue] The panel could not be added on this page; the console API still works.", error);
  }
}

main();
