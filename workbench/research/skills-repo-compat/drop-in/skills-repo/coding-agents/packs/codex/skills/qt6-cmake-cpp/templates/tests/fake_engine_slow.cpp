// fake_engine_slow.cpp — the fixture engine that NEVER FINISHES (in time).
//
// It streams a line every 100 ms and then waits for a long time. Two things
// are proven with it:
//
//   * STREAMING: the shell must show the output while the child is still
//     running, not dump everything at the end (references/subprocess-engine.md
//     §4 — "drain continuously");
//   * TIMEOUT and CANCEL: the watchdog must terminate it, and the Cancel
//     button must kill it, and in both cases nothing may be promoted and
//     the previous good output must survive.
//
// It writes NO output file: a killed run must never leave a half-written
// file behind.
//
// Usage: myapp-engine [--output <path>] <input>

#include <chrono>
#include <cstdio>
#include <fstream>
#include <string>
#include <thread>
#include <vector>

namespace {

std::string valueOf(const std::vector<std::string>& args, const std::string& flag) {
  for (size_t i = 0; i + 1 < args.size(); ++i) {
    if (args[i] == flag) return args[i + 1];
  }
  return std::string();
}

}  // namespace

int main(int argc, char** argv) {
  std::vector<std::string> args(argv + 1, argv + argc);

  // The requested output is truncated up front and then never written to:
  // the point is that a killed run leaves an EMPTY file, not a partial one.
  const std::string outputPath = valueOf(args, "--output");
  if (!outputPath.empty()) {
    std::ofstream out(outputPath, std::ios::binary | std::ios::trunc);
  }

  // Stream for a while so the harness can see output arriving live.
  for (int i = 0; i < 5; ++i) {
    std::fprintf(stdout, "fake_engine_slow: line %d\n", i);
    std::fflush(stdout);
    std::this_thread::sleep_for(std::chrono::milliseconds(100));
  }

  // Then linger far longer than any sane watchdog.
  for (int i = 0; i < 600; ++i) {
    std::this_thread::sleep_for(std::chrono::milliseconds(100));
  }

  std::fprintf(stdout, "fake_engine_slow: finished (the watchdog should have stopped me)\n");
  return 0;
}
