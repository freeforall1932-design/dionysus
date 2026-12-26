// fake_engine_crash.cpp — the fixture engine that CRASHES.
//
// A crash is a failure regardless of the exit code the platform reports
// (references/subprocess-engine.md §5): on Windows the "exit code" of a
// crashed child is an NTSTATUS such as 0xC0000005, and masking it can turn
// a crash into a success.
//
// It aborts on purpose, so the harness can prove that a crash is reported as
// a crash and that nothing is promoted.
//
// Usage: myapp-engine [--output <path>] <input>

#include <cstdio>
#include <cstdlib>
#include <string>
#include <vector>

int main(int argc, char** argv) {
  (void)argc;
  (void)argv;
  std::fprintf(stderr, "fake_engine_crash: about to die\n");
  std::fflush(stderr);
  std::abort();  // SIGABRT / 0xC0000409 — the shell must call this a crash
}
