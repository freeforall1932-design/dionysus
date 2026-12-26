// EngineDiscovery.h — where the engine executable comes from.
//
// The order is explicit and REPORTED, never implicit (references/
// subprocess-engine.md §3):
//
//   1. an explicit override (the GUI's engine field, the CLI's --engine);
//   2. an executable next to the app itself;
//   3. the PATH.
//
// Qt-free on purpose: the GUI and the CLI must find the engine the same way,
// and the rule is worth a unit test that needs no display and no engine.

#pragma once

#include <string>

namespace app::core {

/// The place the engine was found, and why.
struct EngineLocation {
  std::string path;         ///< empty when it was not found
  std::string source;       ///< "override", "next-to-the-app" or "PATH"
  bool found() const { return !path.empty(); }
};

/// Find the engine.
///
/// `overridePath` is the explicit override (may be empty). `applicationDir`
/// is the directory the app runs from. Returns an EngineLocation whose
/// `found()` is false when nothing was found — the caller must then report
/// "engine missing" and exit 3, never exit 0.
EngineLocation locateEngine(const std::string& overridePath, const std::string& applicationDir);

/// The file names looked for next to the app.
extern const char* const kEngineFileNames[2];

}  // namespace app::core
