// Settings.cpp — parsing, validation and formatting. Qt-free.

#include "core/Settings.h"

#include <cctype>
#include <cstdlib>
#include <string>

namespace app::core {

namespace {

std::string trim(const std::string& text) {
  size_t begin = 0;
  size_t end = text.size();
  while (begin < end && std::isspace(static_cast<unsigned char>(text[begin]))) ++begin;
  while (end > begin && std::isspace(static_cast<unsigned char>(text[end - 1]))) --end;
  return text.substr(begin, end - begin);
}

bool parseInt(const std::string& text, int& out) {
  if (text.empty()) return false;
  char* end = nullptr;
  const long value = std::strtol(text.c_str(), &end, 10);
  if (end == nullptr || *end != '\0') return false;
  if (value < -2147483647L || value > 2147483647L) return false;
  out = static_cast<int>(value);
  return true;
}

bool parseBool(const std::string& text, bool& out) {
  if (text == "true" || text == "1" || text == "yes" || text == "on") {
    out = true;
    return true;
  }
  if (text == "false" || text == "0" || text == "no" || text == "off") {
    out = false;
    return true;
  }
  return false;
}

}  // namespace

bool Settings::validate(std::string& error) const {
  if (quality < 1 || quality > 100) {
    error = "quality must be between 1 and 100";
    return false;
  }
  if (threads < 0) {
    error = "threads cannot be negative (0 means auto)";
    return false;
  }
  if (enginePath.find('\n') != std::string::npos ||
      outputDirectory.find('\n') != std::string::npos) {
    error = "paths cannot contain a line break";
    return false;
  }
  error.clear();
  return true;
}

Settings parseSettings(const std::vector<std::string>& lines,
                       std::vector<std::string>& warnings) {
  warnings.clear();
  Settings settings;

  for (size_t index = 0; index < lines.size(); ++index) {
    const std::string raw = trim(lines[index]);
    if (raw.empty() || raw[0] == '#') continue;

    const size_t separator = raw.find('=');
    if (separator == std::string::npos) {
      warnings.push_back("line " + std::to_string(index + 1) + ": expected key=value");
      continue;
    }

    const std::string key = trim(raw.substr(0, separator));
    const std::string value = trim(raw.substr(separator + 1));

    if (key == "enginePath") {
      settings.enginePath = value;
    } else if (key == "outputDirectory") {
      settings.outputDirectory = value;
    } else if (key == "quality") {
      int parsed = 0;
      if (!parseInt(value, parsed)) {
        warnings.push_back("line " + std::to_string(index + 1) + ": quality is not a number");
      } else if (parsed < 1 || parsed > 100) {
        warnings.push_back("line " + std::to_string(index + 1) + ": quality must be 1..100");
      } else {
        settings.quality = parsed;
      }
    } else if (key == "threads") {
      int parsed = 0;
      if (!parseInt(value, parsed)) {
        warnings.push_back("line " + std::to_string(index + 1) + ": threads is not a number");
      } else if (parsed < 0) {
        warnings.push_back("line " + std::to_string(index + 1) + ": threads cannot be negative");
      } else {
        settings.threads = parsed;
      }
    } else if (key == "verbose") {
      bool parsed = false;
      if (!parseBool(value, parsed)) {
        warnings.push_back("line " + std::to_string(index + 1) + ": verbose is not a boolean");
      } else {
        settings.verbose = parsed;
      }
    } else {
      warnings.push_back("line " + std::to_string(index + 1) + ": unknown key '" + key + "'");
    }
  }

  return settings;
}

std::vector<std::string> formatSettings(const Settings& settings) {
  std::vector<std::string> lines;
  lines.push_back("enginePath=" + settings.enginePath);
  lines.push_back("outputDirectory=" + settings.outputDirectory);
  lines.push_back("quality=" + std::to_string(settings.quality));
  lines.push_back("threads=" + std::to_string(settings.threads));
  lines.push_back(settings.verbose ? "verbose=true" : "verbose=false");
  return lines;
}

}  // namespace app::core
