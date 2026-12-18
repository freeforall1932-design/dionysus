/**
 * Userscript entry point (Tampermonkey, Violentmonkey, Greasemonkey, 1DM Browser).
 *
 * The build prepends the metadata block and bundles jsPDF inline, so installing
 * the .user.js needs no network access afterwards — that matters on 1DM, whose
 * @require files are downloaded once at install and then served from its own
 * store, and it removes a whole class of "the CDN changed" breakage.
 */

import * as core from "./core/rescue";
import { fetchRawPdf } from "./core/preflight";
import { attachUi, exposeGlobal, openPanel } from "./host/ui-host";
import { registerMenuCommands } from "./platform";
import { saveBytes } from "./core/output";

function menu(): () => void {
  return registerMenuCommands([
    {
      label: "Rescue PDF: open the panel",
      run: () => {
        openPanel();
      },
    },
    {
      label: "Rescue PDF: start now (saved settings)",
      run: () => {
        openPanel();
      },
    },
    {
      label: "Rescue PDF: check what this viewer allows",
      run: () => {
        const info = core.inspectViewer(document);
        // eslint-disable-next-line no-console
        console.info("[gdrive-pdf-rescue]", info);
      },
    },
  ]);
}

function main(): void {
  // Always expose the engine first: if the UI fails for any reason, the console
  // path (`__gdrivePdfRescue.run()`) still works.
  exposeGlobal("__gdrivePdfRescue", {
    ...core,
    fetchRawPdf,
    saveBytes,
    /** Open the on-page panel (same entry point the console build documents). */
    ui: () => openPanel(),
    help() {
      // eslint-disable-next-line no-console
      console.info(
        "[gdrive-pdf-rescue] Panel: click the floating \"Download PDF\" button, or run " +
          "__gdrivePdfRescue.ui().open(). Headless: __gdrivePdfRescue.downloadPDF({...}).",
      );
    },
  });
  try {
    attachUi({ watch: true });
  } catch (error) {
    // eslint-disable-next-line no-console
    console.error("[gdrive-pdf-rescue] UI failed to install; use the menu command.", error);
  }
  menu();
}

if (document.readyState === "loading") {
  document.addEventListener("DOMContentLoaded", main, { once: true });
} else {
  main();
}
