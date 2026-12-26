// Command.cpp — argv builder implementation. Qt-free on purpose.

#include "core/Command.h"

namespace app::core {

namespace {

bool isSpace(char c) {
  return c == ' ' || c == '\t' || c == '\n' || c == '\r' || c == '\f' || c == '\v';
}

}  // namespace

Command& Command::addFlag(std::string name) {
  if (name.empty()) return *this;
  arguments_.push_back(std::move(name));
  return *this;
}

Command& Command::addOption(std::string name, std::string value) {
  if (name.empty()) return *this;
  arguments_.push_back(std::move(name));
  // An empty value means "the option has no operand". Emitting an empty
  // string here would hand the engine a blank operand, which it would read as
  // the next file name.
  if (!value.empty()) arguments_.push_back(std::move(value));
  return *this;
}

Command& Command::addArgument(std::string value) {
  if (value.empty()) return *this;
  arguments_.push_back(std::move(value));
  return *this;
}

Command& Command::setThreads(int count) {
  if (count <= 0) {
    // "auto" is the engine's own default, expressed as the bare flag.
    return addFlag("--threads");
  }
  return addOption("--threads", std::to_string(count));
}

std::vector<std::string> Command::argv() const {
  std::vector<std::string> out;
  out.reserve(arguments_.size() + 1);
  if (!program_.empty()) out.push_back(program_);
  out.insert(out.end(), arguments_.begin(), arguments_.end());
  return out;
}

std::string shellQuoteForDisplay(const std::string& token) {
  bool needsQuotes = token.empty();
  for (char c : token) {
    if (isSpace(c) || c == '\'' || c == '"' || c == '$' || c == '`' || c == '\\' ||
        c == ';' || c == '&' || c == '|' || c == '<' || c == '>' || c == '(' ||
        c == ')' || c == '*' || c == '?' || c == '[' || c == ']' || c == '{' ||
        c == '}' || c == '~' || c == '#' || c == '!' || c == '\n') {
      needsQuotes = true;
      break;
    }
  }
  if (!needsQuotes) return token;

  std::string out = "'";
  for (char c : token) {
    if (c == '\'') {
      out += "'\\''";
    } else {
      out += c;
    }
  }
  out += "'";
  return out;
}

std::string Command::display() const {
  std::string out;
  const auto parts = argv();
  for (size_t i = 0; i < parts.size(); ++i) {
    if (i != 0) out += ' ';
    out += shellQuoteForDisplay(parts[i]);
  }
  return out;
}

Command buildEngineCommand(const EngineOptions& options) {
  Command command(options.program);
  command.addOption("--quality", std::to_string(options.quality));
  command.setThreads(options.threads);
  if (options.verbose) command.addFlag("--verbose");
  // The output path is passed explicitly: the shell writes to a temporary
  // path and promotes it only after exit 0 AND verification, so the engine
  // must never be told to write the final file directly.
  command.addOption("--output", options.output);
  command.addArgument(options.input);
  return command;
}

}  // namespace app::core
