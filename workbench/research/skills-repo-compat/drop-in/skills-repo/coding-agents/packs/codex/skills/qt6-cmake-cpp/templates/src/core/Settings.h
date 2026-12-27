// Settings.h — the persisted settings of the shell, plus their validation.
//
// The settings live in app_core (not in the GUI) so that they can be tested
// without Qt and without a display, and so that the batch loop can take a
// SNAPSHOT of them instead of reading live widgets mid-run
// (references/testing.md §8, "mid-batch settings snapshot").
//
// The file format is a tiny line-based "key=value" text file. It is
// deliberately boring: a corrupt line is reported with its line number and
// the caller can fall back to defaults instead of losing every setting.

#pragma once

#include <string>
#include <vector>

namespace app::core {

struct Settings {
  std::string enginePath;      // absolute or resolved at run time; empty = auto-detect
  std::string outputDirectory; // empty = next to the source file
  int quality = 85;            // 1..100
  int threads = 0;             // 0 = auto (the engine's own default)
  bool verbose = false;

  /// True when the settings are usable. `error` says why not.
  bool validate(std::string& error) const;
};

/// Parse "key=value" lines. Unknown keys and malformed lines are collected
/// as warnings; the returned Settings always contains usable values (the
/// defaults for whatever could not be parsed).
Settings parseSettings(const std::vector<std::string>& lines,
                       std::vector<std::string>& warnings);

/// Render settings back to "key=value" lines.
std::vector<std::string> formatSettings(const Settings& settings);

}  // namespace app::core
