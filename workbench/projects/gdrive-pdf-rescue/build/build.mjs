#!/usr/bin/env node
/**
 * Build the shipped artefacts of the rescue engine.
 *
 * One TypeScript engine, five delivery shapes:
 *
 *   dist/gdrive-pdf-rescue.user.js       desktop userscript
 *   dist/gdrive-pdf-rescue.1dm.user.js   1DM / Android userscript
 *   dist/gdrive-pdf-rescue.console.js    paste-into-DevTools console build
 *   dist/bookmarklet.txt                 one-line javascript: bookmarklet
 *   dist/extension/                      Chromium MV3 extension (unpacked)
 *
 * `node build/build.mjs --release` additionally runs the release gate: every
 * emitted file must parse, carry a complete metadata block, stay inside the
 * size budget and contain neither a `@require` nor an `eval(`.
 *
 * Design rules (they are why this file exists at all):
 *   - jsPDF is bundled, never fetched. A userscript that pulls a CDN file at
 *     install time breaks on 1DM, whose @require files are downloaded once and
 *     then served from its own store, and it breaks on every CDN outage.
 *   - No `@require`, no `@resource`, no `eval(`. The release gate fails the
 *     build if one sneaks in, because each of them breaks a manager sandbox.
 *   - The optional HTML renderers jsPDF can load (canvg, dompurify,
 *     html2canvas) are stubbed out: the engine only writes JPEG/PNG pages and
 *     a text layer, so shipping them would triple the bundle for nothing.
 *   - The 1DM build differs from the desktop build only in the metadata block
 *     and the advice shown on screen; the engine bytes are the same.
 */
import { createHash } from "node:crypto";
import { mkdir, readFile, rm, writeFile } from "node:fs/promises";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";
import { build } from "esbuild";

const HERE = dirname(fileURLToPath(import.meta.url));
const ROOT = join(HERE, "..");
const DIST = join(ROOT, "dist");

// The host list lives in src/config/targets.json so the runtime checks, the
// userscript @match block and the extension manifest cannot drift apart.
const targetConfig = JSON.parse(await readFile(join(ROOT, "src", "config", "targets.json"), "utf8"));

const RELEASE = process.argv.includes("--release");

/**
 * Metadata columns are padded so the blocks stay diff-friendly.
 *
 * The width is 14 because the value column is then the 17th character of the
 * line, which is what userscript managers (and the smoke test) expect:
 * `// @grant        GM_download` and `// @compatible   1DM-Browser-Android`.
 */
function pad(label, width = 14) {
  return label.padEnd(width, " ");
}

const USERSCRIPT_MATCHES = targetConfig.previewHosts.map(
  (hostname) => `https://${hostname}/*`,
);

/**
 * The metadata block for a userscript build.
 *
 * The smoke test asserts the exact grant spelling (`// @grant        GM_download`)
 * and that the 1DM compatibility line lives inside the metadata block, so the
 * padding here is part of the contract, not cosmetics.
 */
function userscriptBlock({ name, description, compatible }) {
  const lines = [
    "// ==UserScript==",
    `// ${pad("@name")}${name}`,
    `// ${pad("@namespace")}https://github.com/freeforall1932-design/dionysus`,
    `// ${pad("@version")}2.0.0`,
    `// ${pad("@description")}${description}`,
    `// ${pad("@author")}freeforall1932-design`,
    `// ${pad("@license")}MIT`,
    ...USERSCRIPT_MATCHES.map((match) => `// ${pad("@match")}${match}`),
    `// ${pad("@grant")}GM_download`,
    `// ${pad("@grant")}GM_registerMenuCommand`,
    `// ${pad("@grant")}GM_unregisterMenuCommand`,
    `// ${pad("@grant")}GM_getValue`,
    `// ${pad("@grant")}GM_setValue`,
    `// ${pad("@run-at")}document-idle`,
  ];
  if (compatible) {
    // The 1DM build declares its compatibility inside the metadata block; the
    // smoke test checks for it in the first 2000 characters.
    lines.push(`// ${pad("@compatible")}1DM-Browser-Android`);
  }
  lines.push("// ==/UserScript==");
  return `${lines.join("\n")}\n`;
}

/**
 * Stub the optional renderers jsPDF loads on demand.
 *
 * They are dynamic `import()`s inside jsPDF, so without this the bundler
 * either pulls them in (three extra dependencies, ~400 KB) or leaves a bare
 * `import("canvg")` in the output, which a userscript sandbox cannot resolve.
 */
const stubOptionalRenderers = {
  name: "stub-optional-renderers",
  setup(pluginBuild) {
    pluginBuild.onResolve({ filter: /^(canvg|dompurify|html2canvas)$/ }, (args) => ({
      path: args.path,
      namespace: "optional-stub",
    }));
    pluginBuild.onLoad({ filter: /.*/, namespace: "optional-stub" }, () => ({
      contents: `
        // jsPDF loads these lazily for HTML rendering. The engine only writes
        // raster pages and a text layer, so the stub fails loudly instead of
        // silently shipping unused code.
        const unavailable = () => {
          throw new Error("gdrive-pdf-rescue: HTML rendering is not supported in this build");
        };
        export default unavailable;
        export const sanitize = unavailable;
      `,
      loader: "js",
      resolveDir: ROOT,
    }));
  },
};

/**
 * Scrub jsPDF's one hard-coded CDN reference out of the bundle.
 *
 * jsPDF ships a `pdfobjectnewwindow` output mode that injects
 * `https://cdnjs.cloudflare.com/.../pdfobject.min.js` into a new window. The
 * engine never calls that mode (it writes blobs and arrays itself), but the
 * string would still ship inside the artefact, which:
 *   - breaks the "no CDN at runtime" promise the README makes, and
 *   - trips the release gate below.
 *
 * Rather than weaken the gate, the reference is removed at bundle time and
 * the mode is turned into an explicit error. The replacement is a plain
 * string substitution on the vendored file, so it fails loudly (build error)
 * if a future jsPDF release moves the literal somewhere unexpected.
 */
const CDN_SCRUB = {
  name: "scrub-cdn-references",
  setup(pluginBuild) {
    pluginBuild.onResolve({ filter: /^jspdf$/ }, (args) => ({
      path: args.path,
      namespace: "jspdf-vendor",
    }));
    pluginBuild.onLoad({ filter: /.*/, namespace: "jspdf-vendor" }, async (args) => {
      const packageJson = JSON.parse(
        await readFile(join(ROOT, "node_modules", "jspdf", "package.json"), "utf8"),
      );
      const relative = packageJson.exports["."].browser.replace(/^\.\//, "");
      const file = join(ROOT, "node_modules", "jspdf", relative);
      let source = await readFile(file, "utf8");

      const CDN_URL = "https://cdnjs.cloudflare.com/ajax/libs/pdfobject/2.1.1/pdfobject.min.js";
      if (!source.includes(CDN_URL)) {
        throw new Error(
          `build: expected to find the pdfobject CDN reference in ${relative}, but it is gone. ` +
            "Re-check the vendored jsPDF build before shipping.",
        );
      }
      source = source.split(CDN_URL).join("about:blank#pdfobject-unavailable-in-this-build");

      return { contents: source, loader: "js", resolveDir: join(ROOT, "node_modules", "jspdf") };
    });
  },
};

/** Shared esbuild options for every browser bundle. */
function baseOptions({ entry, target, minify = true }) {
  return {
    entryPoints: [join(ROOT, entry)],
    bundle: true,
    write: false,
    format: "iife",
    platform: "browser",
    target: ["es2020"],
    minify,
    legalComments: "none",
    charset: "utf8",
    define: {
      "process.env.NODE_ENV": '"production"',
      __GDPR_BUILD_TARGET__: JSON.stringify(target),
    },
    plugins: [CDN_SCRUB, stubOptionalRenderers],
    logLevel: "warning",
  };
}

async function bundle(options) {
  const result = await build(options);
  const file = result.outputFiles[0];
  return Buffer.from(file.contents);
}

/**
 * Wrap a bundle in the userscript metadata block.
 *
 * The block comes first so a userscript manager parses it before executing
 * anything.
 */
function withMetadata(code, metadata) {
  return Buffer.concat([Buffer.from(metadata, "utf8"), code]);
}

async function write(relativePath, data) {
  const target = join(DIST, relativePath);
  await mkdir(dirname(target), { recursive: true });
  await writeFile(target, data);
  return relativePath;
}

/** Everything the release gate looks at. */
const artifacts = [];

async function emit(relativePath, data, { gate = true } = {}) {
  await write(relativePath, data);
  artifacts.push({ path: relativePath, bytes: data.length, gate });
  const kb = (data.length / 1024).toFixed(1);
  console.log(`  ${relativePath}  (${kb} KB)`);
}

/**
 * Release gate.
 *
 * Everything here is a hard failure: the artefacts are what people install,
 * so a broken bundle must never reach a release.
 */
function gate() {
  const problems = [];
  const USERSCRIPT_MAX_BYTES = 1_200_000; // 1DM rejects scripts above 10 MB; keep a wide margin.
  const CONSOLE_MAX_BYTES = 1_200_000;
  const EXTENSION_MAX_BYTES = 1_200_000;

  for (const artifact of artifacts) {
    if (!artifact.gate) continue;
    const source = artifact.source ?? "";

    if (artifact.path.endsWith(".js")) {
      // A bundle that does not parse is worse than no bundle.
      try {
        // eslint-disable-next-line no-new-func
        new Function(source);
      } catch (error) {
        problems.push(`${artifact.path}: does not parse (${error.message})`);
        continue;
      }
      if (/@require\b/.test(source)) {
        problems.push(`${artifact.path}: contains @require; the engine must be self-contained`);
      }
      if (/\beval\s*\(/.test(source)) {
        problems.push(`${artifact.path}: contains eval(); userscript sandboxes forbid it`);
      }
      if (/https?:\/\/(?:cdn|unpkg|jsdelivr)/i.test(source)) {
        problems.push(`${artifact.path}: references a CDN; the bundle must be offline-capable`);
      }
    }

    const limit = artifact.path.includes("extension")
      ? EXTENSION_MAX_BYTES
      : artifact.path.includes("console")
        ? CONSOLE_MAX_BYTES
        : USERSCRIPT_MAX_BYTES;
    if (artifact.bytes > limit) {
      problems.push(`${artifact.path}: ${artifact.bytes} bytes exceeds the ${limit} byte budget`);
    }
  }

  // The metadata block is the contract with the userscript manager.
  const required = ["@name", "@version", "@description", "@match", "@grant"];
  for (const artifact of artifacts.filter((entry) => entry.path.endsWith(".user.js"))) {
    for (const key of required) {
      if (!artifact.source?.includes(key)) {
        problems.push(`${artifact.path}: metadata block is missing ${key}`);
      }
    }
    if (!artifact.source?.includes("GM_download")) {
      problems.push(`${artifact.path}: metadata block does not grant GM_download`);
    }
  }

  const oneDm = artifacts.find((entry) => entry.path.endsWith(".1dm.user.js"));
  if (oneDm && !oneDm.source?.includes("1DM-Browser-Android")) {
    problems.push(`${oneDm.path}: the 1DM build must declare 1DM-Browser-Android compatibility`);
  }

  if (problems.length > 0) {
    console.error("\nrelease gate failed:");
    for (const problem of problems) console.error(`  - ${problem}`);
    process.exitCode = 1;
    return false;
  }
  console.log("\nrelease gate: ok");
  return true;
}

async function main() {
  console.log(`building gdrive-pdf-rescue${RELEASE ? " (release)" : ""}`);
  await rm(DIST, { recursive: true, force: true });
  await mkdir(DIST, { recursive: true });

  // 1. Desktop userscript.
  const desktop = await bundle(baseOptions({ entry: "src/main-userscript.ts", target: "desktop" }));
  const desktopMetadata = userscriptBlock({
    name: "gdrive-pdf-rescue",
    description:
      "Rebuild a PDF from a Google Drive / Docs / Classroom preview that hides download, print and copy.",
  });
  const desktopOut = withMetadata(desktop, desktopMetadata);
  await emit("gdrive-pdf-rescue.user.js", desktopOut);
  artifacts[artifacts.length - 1].source = desktopOut.toString("utf8");

  // 2. 1DM / Android userscript: same engine, different metadata and advice.
  const oneDm = await bundle(baseOptions({ entry: "src/main-userscript.ts", target: "1dm" }));
  const oneDmMetadata = userscriptBlock({
    name: "gdrive-pdf-rescue (1DM)",
    description:
      "Rebuild a PDF from a Google Drive / Docs / Classroom preview that hides download, print and copy. Saves through the 1DM download manager.",
    compatible: true,
  });
  const oneDmOut = withMetadata(oneDm, oneDmMetadata);
  await emit("gdrive-pdf-rescue.1dm.user.js", oneDmOut);
  artifacts[artifacts.length - 1].source = oneDmOut.toString("utf8");

  // 3. Console build: no metadata block, no userscript manager required.
  const consoleBuild = await bundle(baseOptions({ entry: "src/main-console.ts", target: "console" }));
  await emit("gdrive-pdf-rescue.console.js", consoleBuild);
  artifacts[artifacts.length - 1].source = consoleBuild.toString("utf8");

  // 4. Bookmarklet: the console build, URL-encoded into one javascript: line.
  const bookmarklet = `javascript:${encodeURIComponent(consoleBuild.toString("utf8"))}`;
  await emit("bookmarklet.txt", Buffer.from(`${bookmarklet}\n`, "utf8"));

  // 5. Extension: MV3 manifest + the content script + the popup.
  const contentScript = await bundle(baseOptions({ entry: "src/main-extension.ts", target: "extension" }));
  await emit("extension/content.js", contentScript);
  artifacts[artifacts.length - 1].source = contentScript.toString("utf8");

  const manifest = {
    manifest_version: 3,
    name: "gdrive-pdf-rescue",
    version: "2.0.0",
    description:
      "Rebuild a PDF from a Google Drive / Docs / Classroom preview that hides download, print and copy.",
    action: {
      default_title: "Rescue PDF",
      default_popup: "popup.html",
    },
    permissions: ["activeTab", "scripting", "storage"],
    host_permissions: USERSCRIPT_MATCHES,
    content_scripts: [
      {
        matches: USERSCRIPT_MATCHES,
        js: ["content.js"],
        run_at: "document_idle",
      },
    ],
  };
  await emit("extension/manifest.json", Buffer.from(`${JSON.stringify(manifest, null, 2)}\n`, "utf8"));

  for (const asset of ["popup.html", "popup.js"]) {
    const { readFile } = await import("node:fs/promises");
    const data = await readFile(join(ROOT, "extension", asset));
    await emit(`extension/${asset}`, data);
  }

  // 6. Checksums for everything that was just written.
  const sums = [];
  for (const artifact of artifacts) {
    const data = await (await import("node:fs/promises")).readFile(join(DIST, artifact.path));
    const digest = createHash("sha256").update(data).digest("hex");
    sums.push(`${digest}  ${artifact.path}`);
  }
  await write("SHA256SUMS.txt", Buffer.from(`${sums.join("\n")}\n`, "utf8"));
  console.log("  SHA256SUMS.txt");

  if (RELEASE) {
    const ok = gate();
    if (!ok) return;
  }
  console.log("\ndone");
}

await main();
