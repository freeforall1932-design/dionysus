// Command.h — the argv builder for the engine.
//
// Why this is a separate, Qt-free piece: the argument list is the contract
// with the engine, and it must be testable without a GUI, without Qt and
// without the engine being installed (references/subprocess-engine.md §2).
//
// Rules encoded here (each one prevents a real failure):
//   * argv is a LIST of strings. Nothing is ever concatenated into a shell
//     string, so a file named "foo;rm -rf.gif" is just a file.
//   * An option with an empty value emits NOTHING. An empty operand would be
//     read by the engine as the next file name.
//   * "threads = auto" emits the bare flag, never "-j1" and never an empty
//     value. The engine's own default is what "auto" means.
//   * Positional arguments are appended in order, after the options.
//
// Written fresh for this skill; part of the drop-in skeleton.

#pragma once

#include <string>
#include <vector>

namespace app::core {

/// The engine options that every port of the app shares.
///
/// The GUI fills this in from its widgets and the CLI fills it in from its
/// arguments; both then call buildEngineCommand(). One builder means the two
/// ports cannot drift apart — and the test suite asserts they agree
/// (references/subprocess-engine.md §5: "a second implementation must map
/// onto it by test").
struct EngineOptions {
  std::string program;  ///< the engine executable
  std::string input;    ///< the input file
  std::string output;   ///< where the engine must write — NEVER the final
                        ///< path: the shell writes to a pending path and
                        ///< promotes it only after exit 0 AND verification
  int quality = 85;     ///< 1..100
  int threads = 0;      ///< 0 = auto (the engine applies its own default)
  bool verbose = false;
};

/// One engine invocation, as an argv list.
class Command {
 public:
  Command() = default;
  explicit Command(std::string program) : program_(std::move(program)) {}

  Command& setProgram(std::string program) {
    program_ = std::move(program);
    return *this;
  }

  /// A bare switch, e.g. "--verbose". Emitted verbatim.
  Command& addFlag(std::string name);

  /// A switch with a value, e.g. "--quality 92".
  /// An empty value emits the flag WITHOUT a value — never an empty operand.
  Command& addOption(std::string name, std::string value);

  /// A positional argument. An empty value emits nothing.
  Command& addArgument(std::string value);

  /// The thread-count option. `count <= 0` means "auto": the bare flag, so
  /// the engine applies its own default. A positive count emits "--threads N".
  Command& setThreads(int count);

  const std::string& program() const { return program_; }
  const std::vector<std::string>& arguments() const { return arguments_; }

  /// The full argv, program first. This is what QProcess::setArguments gets.
  std::vector<std::string> argv() const;

  /// A one-line, human-readable rendering for the read-only command pane.
  /// Shell-quoted for READING only; never fed to a shell.
  std::string display() const;

  /// True when the command can be run at all (a program was named).
  bool isRunnable() const { return !program_.empty(); }

 private:
  std::string program_;
  std::vector<std::string> arguments_;
};

/// Build the engine argv from the shared options. This is the ONLY place the
/// argv is assembled: the GUI and the CLI both go through it.
Command buildEngineCommand(const EngineOptions& options);

/// Quote one token for display. Single quotes, with embedded quotes escaped.
std::string shellQuoteForDisplay(const std::string& token);

}  // namespace app::core
