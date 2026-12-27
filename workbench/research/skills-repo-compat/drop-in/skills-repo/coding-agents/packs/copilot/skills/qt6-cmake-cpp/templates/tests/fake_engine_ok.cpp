// fake_engine_ok.cpp — the fixture engine that SUCCEEDS.
//
// The GUI harness launches a real process, so it needs a real program to
// launch. This one parses the same flags the shell builds, writes a
// non-empty output file, and exits 0.
//
// It is deliberately tiny and Qt-free: it must build and run on a machine
// with no Qt at all, because it stands in for a third-party engine.
//
// Usage: myapp-engine [--quality N] [--threads N] [--verbose]
//                    [--output <path>] <input>
//
// The shell always passes --output: it writes to a temporary path and
// promotes it only after exit 0 AND verification, so the engine must never
// be asked to write the final file directly.

#include <cstdio>
#include <cstdlib>
#include <fstream>
#include <string>
#include <vector>

namespace {

bool hasFlag(const std::vector<std::string>& args, const std::string& flag) {
  for (const auto& arg : args) {
    if (arg == flag) return true;
  }
  return false;
}

std::string valueOf(const std::vector<std::string>& args, const std::string& flag) {
  for (size_t i = 0; i + 1 < args.size(); ++i) {
    if (args[i] == flag) return args[i + 1];
  }
  return std::string();
}

/// The single positional argument (everything that is not a flag or a value).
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

  if (outputPath.empty()) {
    outputPath = inputPath + ".out";
  }
  if (inputPath.empty()) {
    std::fprintf(stderr, "fake_engine_ok: no input file\n");
    return 2;
  }

  std::ofstream out(outputPath, std::ios::binary | std::ios::trunc);
  if (!out) {
    std::fprintf(stderr, "fake_engine_ok: cannot write %s\n", outputPath.c_str());
    return 3;
  }
  const std::string quality = valueOf(args, "--quality");
  out << "fake engine output\n";
  out << "input=" << inputPath << "\n";
  out << "quality=" << (quality.empty() ? std::string("default") : quality) << "\n";
  if (hasFlag(args, "--verbose")) out << "verbose=true\n";
  out.close();

  std::fprintf(stdout, "fake_engine_ok: wrote %s\n", outputPath.c_str());
  return 0;
}
