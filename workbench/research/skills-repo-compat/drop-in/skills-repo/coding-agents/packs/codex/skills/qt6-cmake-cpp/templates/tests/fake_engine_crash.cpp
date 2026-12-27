// fake_engine_crash.cpp — the fixture engine that CRASHES.
//
// A crash is a failure regardless of the exit code the platform reports
// (references/subprocess-engine.md §5): on Windows the "exit code" of a
// crashed child is an NTSTATUS such as 0xC0000005, and masking it can turn
// a crash into a success.
//
// The way to die differs per platform, and it matters:
//
//   * POSIX   — abort() raises SIGABRT, the child dies from a signal, and
//               QProcess reports exitStatus() == QProcess::CrashExit.
//   * Windows — there are no signals. abort() would terminate the child with
//               the ordinary exit code 3, which QProcess reports as a NORMAL
//               exit with a failing code: the shell would then correctly call
//               it "failed", not "crashed", and the crash path would never be
//               exercised. An access violation is an NTSTATUS, and Qt maps
//               the 0x80000000..0xD0000000 range to QProcess::CrashExit, so
//               raising one is a real crash on this platform too.
//
// It dies on purpose, so the harness can prove that a crash is reported as
// a crash and that nothing is promoted.
//
// Usage: myapp-engine [--output <path>] <input>

#include <cstdio>
#include <cstdlib>

#if defined(_WIN32)
#include <windows.h>
#endif

int main(int argc, char** argv) {
  (void)argc;
  (void)argv;
  std::fprintf(stderr, "fake_engine_crash: about to die\n");
  std::fflush(stderr);
#if defined(_WIN32)
  // STATUS_ACCESS_VIOLATION. The exception code is what the parent reads
  // back as the child's exit status.
  RaiseException(0xC0000005, EXCEPTION_NONCONTINUABLE, 0, nullptr);
#else
  std::abort();  // SIGABRT — the shell must call this a crash
#endif
}
