// CliOptions.cpp — the CLI's argument parsing and exit-code contract.
// Qt-free on purpose: the contract is testable without Qt.

#include "core/CliOptions.h"

#include <cstdlib>
#include <string>

namespace app::core {

namespace {

bool parseInt(const std::string& text, int& out) {
  if (text.empty()) return false;
  errno = 0;
  char* end = nullptr;
  const long value = std::strtol(text.c_str(), &end, 10);
  if (errno != 0 || end == nullptr || *end != '\0') return false;
  if (value < -2147483647L || value > 2147483647L) return false;
  out = static_cast<int>(value);
  return true;
}

}  // namespace

bool parseCliOptions(const std::vector<std::string>& args, CliOptions& options,
                     std::string& error) {
  error.clear();
  options = CliOptions();

  bool sawInput = false;
  for (size_t i = 0; i < args.size(); ++i) {
    const std::string& arg = args[i];

    if (arg == "--help" || arg == "-h") {
      options.helpRequested = true;
      return true;
    }

    if (arg == "--verbose") {
      options.verbose = true;
      continue;
    }

    // Every value-taking option: the value must be present and must not be
    // swallowed as a positional.
    auto takeValue = [&](std::string& target) -> bool {
      if (i + 1 >= args.size()) {
        error = "option " + arg + " needs a value";
        return false;
      }
      target = args[++i];
      if (target.empty()) {
        error = "option " + arg + " needs a non-empty value";
        return false;
      }
      return true;
    };

    if (arg == "--engine") {
      if (!takeValue(options.enginePath)) return false;
      continue;
    }
    if (arg == "--output") {
      if (!takeValue(options.outputPath)) return false;
      continue;
    }
    if (arg == "--quality") {
      std::string value;
      if (!takeValue(value)) return false;
      if (!parseInt(value, options.quality)) {
        error = "--quality must be a number, got '" + value + "'";
        return false;
      }
      if (options.quality < 1 || options.quality > 100) {
        error = "--quality must be between 1 and 100, got " + value;
        return false;
      }
      continue;
    }
    if (arg == "--threads") {
      std::string value;
      if (!takeValue(value)) return false;
      if (value == "auto") {
        options.threads = 0;
        continue;
      }
      if (!parseInt(value, options.threads)) {
        error = "--threads must be a number or 'auto', got '" + value + "'";
        return false;
      }
      if (options.threads < 0 || options.threads > 1024) {
        error = "--threads must be between 0 and 1024, got " + value;
        return false;
      }
      continue;
    }
    if (arg == "--timeout") {
      std::string value;
      if (!takeValue(value)) return false;
      if (!parseInt(value, options.timeoutSeconds)) {
        error = "--timeout must be a number of seconds, got '" + value + "'";
        return false;
      }
      if (options.timeoutSeconds < 1 || options.timeoutSeconds > 86400) {
        error = "--timeout must be between 1 and 86400 seconds, got " + value;
        return false;
      }
      continue;
    }

    if (arg.rfind("--", 0) == 0) {
      // An unknown option is a usage error. It must NEVER be ignored: an
      // ignored typo silently runs the engine with different settings.
      error = "unknown option '" + arg + "'";
      return false;
    }

    if (arg.rfind("-", 0) == 0 && arg.size() > 1) {
      error = "unknown option '" + arg + "'";
      return false;
    }

    if (sawInput) {
      error = "more than one input file given ('" + options.inputPath + "' and '" + arg + "')";
      return false;
    }
    options.inputPath = arg;
    sawInput = true;
  }

  if (options.helpRequested) return true;

  if (!sawInput) {
    error = "no input file given";
    return false;
  }
  if (options.outputPath.empty()) {
    options.outputPath = options.inputPath + ".out";
  }
  return true;
}

std::string cliUsage(const std::string& programName) {
  return "Usage: " + programName +
         " [options] <input>\n"
         "\n"
         "Options:\n"
         "  --engine <path>     the engine executable (default: auto-detect)\n"
         "  --output <path>     the output file (default: <input>.out)\n"
         "  --quality <1..100>  the quality setting (default: 85)\n"
         "  --threads <n|auto>  the thread count (default: auto)\n"
         "  --timeout <seconds> the watchdog deadline (default: 300)\n"
         "  --verbose           ask the engine for verbose output\n"
         "  -h, --help          print this help and exit\n"
         "\n"
         "Exit codes (the same contract the GUI uses):\n"
         "  0  the engine succeeded and the output was written\n"
         "  1  the engine failed, crashed, or produced no usable output\n"
         "  2  usage error: unknown option, bad value, or no input file\n"
         "  3  the engine executable could not be found\n"
         "  4  the engine timed out\n";
}

int exitCodeFor(bool engineMissing, bool timedOut, bool succeeded) {
  if (engineMissing) return static_cast<int>(ExitCode::EngineMissing);
  if (timedOut) return static_cast<int>(ExitCode::TimedOut);
  if (succeeded) return static_cast<int>(ExitCode::Ok);
  return static_cast<int>(ExitCode::EngineFailed);
}

}  // namespace app::core
