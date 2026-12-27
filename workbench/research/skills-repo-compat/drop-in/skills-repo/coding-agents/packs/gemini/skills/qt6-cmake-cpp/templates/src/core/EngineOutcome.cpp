// EngineOutcome.cpp — see EngineOutcome.h.

#include "core/EngineOutcome.h"

namespace app::core {

bool isCrashStatusCode(int exitCode) {
  // The exit code arrives as a signed int; the NTSTATUS range is
  // 0x80000000..0xD0000000 unsigned. Compare on the unsigned value so the
  // comparison is the same on every compiler and every platform.
  const unsigned int code = static_cast<unsigned int>(exitCode);
  return code >= 0x80000000u && code < 0xD0000000u;
}

EngineOutcome classifyEngineOutcome(int exitCode, bool crashed) {
  if (crashed) return EngineOutcome::Crashed;
  // The platform did not call it a crash, but an NTSTATUS is one anyway.
  if (isCrashStatusCode(exitCode)) return EngineOutcome::Crashed;
  if (exitCode != 0) return EngineOutcome::Failed;
  return EngineOutcome::Completed;
}

const char* describeEngineOutcome(EngineOutcome outcome) {
  switch (outcome) {
    case EngineOutcome::Completed:
      return "completed";
    case EngineOutcome::Failed:
      return "failed";
    case EngineOutcome::Crashed:
      return "crashed";
  }
  return "unknown";
}

}  // namespace app::core
