/**
 * Which delivery shape this bundle is.
 *
 * `build/build.mjs` compiles the same engine five times (desktop userscript,
 * 1DM userscript, console snippet, extension content script, bookmarklet) and
 * injects the target name as a compile-time constant. Reading it through
 * `typeof` keeps the sources runnable straight from the tree — the unit tests
 * import `src/core/rescue.ts` without any build step — where the target falls
 * back to "desktop".
 *
 * The only behavioural difference between the shapes is the save transport and
 * the on-screen advice; the engine itself is identical (see docs/1DM.md).
 */

export type BuildTarget = "desktop" | "1dm" | "console" | "extension";

declare const __GDPR_BUILD_TARGET__: string | undefined;

function readTarget(): BuildTarget {
  const raw = typeof __GDPR_BUILD_TARGET__ === "string" ? __GDPR_BUILD_TARGET__ : "";
  if (raw === "1dm" || raw === "console" || raw === "extension") return raw;
  return "desktop";
}

/** The shape this bundle was compiled for. */
export const BUILD_TARGET: BuildTarget = readTarget();

/**
 * True for the Android/1DM build, which saves through the userscript manager's
 * `GM_download` (a blob: URL that 1DM routes to its own download dialog) and
 * therefore needs the "keep the tab in the foreground" advice.
 */
export const IS_1DM: boolean = BUILD_TARGET === "1dm";
