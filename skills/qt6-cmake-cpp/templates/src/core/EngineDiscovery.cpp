// EngineDiscovery.cpp — the engine lookup. Qt-free on purpose.

#include "core/EngineDiscovery.h"

#include <cstdlib>
#include <filesystem>
#include <system_error>
#include <vector>

namespace app::core {

namespace fs = std::filesystem;

const char* const kEngineFileNames[2] = {"myapp-engine", "myapp-engine.exe"};

namespace {

bool isExecutableFile(const fs::path& path) {
  std::error_code ec;
  if (!fs::is_regular_file(path, ec)) return false;
#if defined(_WIN32)
  return true;  // Windows has no executable bit; the extension decides.
#else
  const fs::perms permissions = fs::status(path, ec).permissions();
  if (ec) return false;
  // A readable, non-directory file is enough for the caller to try it; the
  // spawn itself reports a clearer error than a permission guess here.
  return (permissions & fs::perms::owner_read) != fs::perms::none;
#endif
}

std::string toNative(const fs::path& path) {
  return path.lexically_normal().string();
}

/// Split a PATH value. Windows uses ';', POSIX uses ':'.
std::vector<std::string> splitPath(const std::string& value) {
#ifdef _WIN32
  const char separator = ';';
#else
  const char separator = ':';
#endif
  std::vector<std::string> parts;
  std::string current;
  for (char c : value) {
    if (c == separator) {
      if (!current.empty()) parts.push_back(current);
      current.clear();
    } else {
      current.push_back(c);
    }
  }
  if (!current.empty()) parts.push_back(current);
  return parts;
}

}  // namespace

EngineLocation locateEngine(const std::string& overridePath, const std::string& applicationDir) {
  EngineLocation location;

  // 1. The explicit override wins, even if it does not exist: a user who
  //    typed a path must be told that path is wrong, not silently given a
  //    different engine.
  if (!overridePath.empty()) {
    const fs::path candidate(overridePath);
    if (isExecutableFile(candidate)) {
      location.path = toNative(fs::absolute(candidate));
      location.source = "override";
    } else {
      location.source = "override";
    }
    return location;
  }

  // 2. Next to the app.
  if (!applicationDir.empty()) {
    for (const char* name : kEngineFileNames) {
      const fs::path candidate = fs::path(applicationDir) / name;
      if (isExecutableFile(candidate)) {
        location.path = toNative(candidate);
        location.source = "next-to-the-app";
        return location;
      }
    }
  }

  // 3. The PATH.
  const char* pathEnv = std::getenv("PATH");
  if (pathEnv != nullptr) {
    for (const std::string& directory : splitPath(pathEnv)) {
      std::error_code ec;
      const fs::path directoryPath(directory);
      if (!fs::is_directory(directoryPath, ec)) continue;
      for (const char* name : kEngineFileNames) {
        const fs::path candidate = directoryPath / name;
        if (isExecutableFile(candidate)) {
          location.path = toNative(candidate);
          location.source = "PATH";
          return location;
        }
      }
    }
  }

  return location;
}

}  // namespace app::core
