// fake_engine_fail.cpp — the fixture engine that FAILS.
//
// It parses the same flags the shell builds, creates the requested output
// file (EMPTY — the failure mode that must never be promoted), and exits
// with the engine's "refused" code.
//
// Why the empty file matters: the shell must verify the output, not trust
// the exit code. An engine that exits non-zero but leaves a file behind is
// exactly the case where "exit 0" is not enough.
//
// Usage: myapp-engine [--quality N] [--threads N] [--verbose]
//                    [--output <path>] <input>

#include <cstdio>
#include <fstream>
#include <string>
#include <vector>

namespace {

std::string valueOf(const std::vector<std::string>& args, const std::string& flag) {
  for (size_t i = 0; i + 1 < args.size(); ++i) {
    if (args[i] == flag) return args[i + 1];
  }
  return std::string();
}

std::string positional(const std::vector<std::string>& args) {
  for (size_t i = 0; i < args.size(); ++i) {
    if (args[i].rfind("--", 0) == 0) {
      const bool hasValue = (args[i] == "--quality" || args[i] == "--threads" ||
                              args[i] == "--output");
      if (hasValue) ++i;
      continue;
    }
    return args[i];
  }
  return std::string();
}

}  // namespace

int main(int argc, char** argv) {
  std::vector<std::string> args(argv + 1, argv + argc);

  std::string outputPath = valueOf(args, "--output");
  const std::string inputPath = positional(args);
  if (outputPath.empty() && !inputPath.empty()) outputPath = inputPath + ".out";

  // Leave an EMPTY file behind: the shell must not promote it.
  if (!outputPath.empty()) {
    std::ofstream out(outputPath, std::ios::binary | std::ios::trunc);
    if (!out) {
      std::fprintf(stderr, "fake_engine_fail: cannot write %s\n", outputPath.c_str());
      return 3;
    }
  }

  std::fprintf(stderr, "fake_engine_fail: the input could not be handled\n");
  return 2;  // the engine's documented "refused" code
}
