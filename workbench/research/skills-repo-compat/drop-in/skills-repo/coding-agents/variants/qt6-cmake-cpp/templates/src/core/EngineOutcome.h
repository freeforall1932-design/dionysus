// EngineOutcome.h — how a finished engine process is classified.
//
// Why this is a separate, Qt-free piece: the classification is a contract
// between the engine and the shell, and the GUI and the CLI must not drift
// apart on it. A crash has to be recognised as a crash on every platform,
// and that cannot be left to "whatever the platform reports" (see below).
//
// The trap this file exists to close (references/subprocess-engine.md §5):
//
//   * On POSIX a child killed by a signal makes QProcess report
//     QProcess::CrashExit.
//   * On Windows there are no signals. A child that dies of an access
//     violation leaves an NTSTATUS (0xC0000005 and friends) as its "exit
//     code", and only the 0x80000000..0xD0000000 range means "crashed".
//     Masking that value with `& 0xff` yields 5 — or 0 for some values —
//     which turns a crash into a success.
//   * A child that merely exits with a nonzero code is a FAILURE, not a
//     crash, and must never be reported as one.
//
// So the classification takes the exit code AND the platform's own verdict,
// and it is the same function in both ports.
//
// Written fresh for this skill; part of the drop-in skeleton.

#pragma once

namespace app::core {

/// What the shell concluded about a finished engine process.
enum class EngineOutcome {
  Completed,  ///< exit code 0 — the output may be verified and promoted
  Failed,     ///< a nonzero exit code that is not a crash
  Crashed,    ///< the process died abnormally
};

/// True when the exit code belongs to the Windows NTSTATUS crash range
/// (0x80000000..0xD0000000). False on every ordinary exit code.
///
/// The comparison is done on the full 32-bit value on purpose: the low byte
/// of an NTSTATUS says nothing about what happened.
bool isCrashStatusCode(int exitCode);

/// Classify a finished engine process.
///
/// @param exitCode the code the platform reported
/// @param crashed  true when the platform itself says the process died
///                 abnormally (QProcess::CrashExit on both platforms)
EngineOutcome classifyEngineOutcome(int exitCode, bool crashed);

/// A short, human-readable phrase for the outcome. Used in status text.
const char* describeEngineOutcome(EngineOutcome outcome);

}  // namespace app::core
