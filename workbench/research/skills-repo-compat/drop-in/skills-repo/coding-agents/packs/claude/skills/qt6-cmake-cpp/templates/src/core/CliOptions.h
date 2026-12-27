// CliOptions.h — the CLI's argument contract and its exit codes.
//
// The CLI is the SECOND port of the app (the first is the GUI). Two rules
// from references/subprocess-engine.md §5 apply to it:
//
//   * "Unknown arguments or malformed values must not exit 0." So an unknown
//     option is a usage error, not a shrug.
//   * "The CLI surface of your own app needs one documented exit-code
//     contract ... shared by every port of the app; a second implementation
//     must map onto it by test."
//
// So the exit codes live here, in the Qt-free core, and the GUI maps its
// outcomes onto the SAME numbers. The mapping is asserted by test_core.
//
// This header is Qt-free on purpose: the contract can be tested without a
// display, without Qt and without the engine being installed.

#pragma once

#include <string>
#include <vector>

namespace app::core {

/// The documented exit-code contract of this app. Every port uses it.
enum class ExitCode {
  Ok = 0,           ///< the engine succeeded and the output was promoted
  EngineFailed = 1, ///< the engine exited non-zero, crashed, or wrote nothing
  Usage = 2,        ///< unknown argument, malformed value, missing input
  EngineMissing = 3,///< the engine executable could not be found
  TimedOut = 4,     ///< the watchdog deadline passed
};

/// The parsed command line.
struct CliOptions {
  std::string enginePath;  ///< empty = auto-detect
  std::string inputPath;   ///< required
  std::string outputPath;  ///< empty = <input>.out
  int quality = 85;        ///< 1..100
  int threads = 0;         ///< 0 = auto
  bool verbose = false;
  int timeoutSeconds = 300;///< the watchdog deadline
  bool helpRequested = false;
};

/// Parse the CLI arguments (argv WITHOUT argv[0]).
///
/// Returns false and fills `error` on a usage error: an unknown option, a
/// missing value, a malformed number, an out-of-range number, or no input
/// file. A usage error MUST exit 2 and MUST NOT start the engine.
bool parseCliOptions(const std::vector<std::string>& args, CliOptions& options, std::string& error);

/// The usage text, including the exit-code contract.
std::string cliUsage(const std::string& programName);

/// The exit code for a given outcome of a run. Shared by every port.
int exitCodeFor(bool engineMissing, bool timedOut, bool succeeded);

}  // namespace app::core
