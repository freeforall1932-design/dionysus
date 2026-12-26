// test_core.cpp — the core unit suite.
//
// Plain C++: no Qt, no test framework. The build target links ONLY app_core,
// so this binary is also the proof that the core really is Qt-free (the
// CMakeLists says so; this file makes it true).
//
// The style is deliberately the same as the offscreen harness: a CHECK macro
// that counts, prints the failing expression, and exits non-zero. A crash
// prints no FAIL line, so CI must check the exit status.

#include <cstdio>
#include <filesystem>
#include <fstream>
#include <string>
#include <vector>

#include "core/CliOptions.h"
#include "core/Command.h"
#include "core/EngineDiscovery.h"
#include "core/EngineOutcome.h"
#include "core/Settings.h"

namespace {

int g_checks = 0;
int g_fails = 0;

#define CHECK(expr)                                                        \
  do {                                                                     \
    ++g_checks;                                                            \
    if (!(expr)) {                                                         \
      ++g_fails;                                                           \
      std::fprintf(stderr, "FAIL %s:%d  %s\n", __FILE__, __LINE__, #expr); \
    }                                                                      \
  } while (0)

#define CHECK_EQ(a, b)                                                            \
  do {                                                                            \
    ++g_checks;                                                                   \
    if (!((a) == (b))) {                                                          \
      ++g_fails;                                                                  \
      std::fprintf(stderr, "FAIL %s:%d  %s == %s\n", __FILE__, __LINE__, #a, #b); \
    }                                                                             \
  } while (0)

using app::core::Command;

Command sample() {
  Command command("myapp-engine");
  command.addOption("--quality", "92");
  command.setThreads(4);
  command.addFlag("--verbose");
  command.addArgument("input.gif");
  return command;
}

void argvIsAList() {
  const auto argv = sample().argv();
  // program, --quality, 92, --threads, 4, --verbose, input.gif
  CHECK_EQ(argv.size(), static_cast<size_t>(7));
  CHECK_EQ(argv[0], std::string("myapp-engine"));
  CHECK_EQ(argv[1], std::string("--quality"));
  CHECK_EQ(argv[2], std::string("92"));
  CHECK_EQ(argv[3], std::string("--threads"));
  CHECK_EQ(argv[4], std::string("4"));
  CHECK_EQ(argv[5], std::string("--verbose"));
  // The input is the last operand.
  CHECK_EQ(argv.back(), std::string("input.gif"));
}

void emptyValuesEmitNothing() {
  Command command("engine");
  command.addOption("--quality", "");
  command.addArgument("");
  const auto argv = command.argv();
  // "--quality" is present, but NO empty operand follows it, and no empty
  // positional was added: an empty operand would be read as the next file.
  CHECK_EQ(argv.size(), static_cast<size_t>(2));
  CHECK_EQ(argv[1], std::string("--quality"));
  for (const auto& token : argv) {
    CHECK(!token.empty());
  }
}

void autoThreadsIsTheBareFlag() {
  Command command("engine");
  command.setThreads(0);
  const auto argv = command.argv();
  CHECK_EQ(argv.size(), static_cast<size_t>(2));
  CHECK_EQ(argv[1], std::string("--threads"));
  CHECK(argv[1] != "--threads 0");
}

void displayQuotesWhatNeedsQuoting() {
  Command command("engine");
  command.addArgument("two words.gif");
  const std::string shown = command.display();
  CHECK(shown.find("'two words.gif'") != std::string::npos);
  CHECK(shown.find(";") == std::string::npos || shown.find("'") != std::string::npos);
}

void displayNeverInventsAShellString() {
  Command command("engine");
  command.addArgument("a;rm -rf.gif");
  const std::string shown = command.display();
  // The dangerous characters survive only inside quotes; the value is never
  // silently reinterpreted.
  CHECK(shown.find("'a;rm -rf.gif'") != std::string::npos);
}

void settingsRoundTrip() {
  app::core::Settings settings;
  settings.enginePath = "/opt/engine";
  settings.outputDirectory = "/tmp/out";
  settings.quality = 92;
  settings.threads = 4;
  settings.verbose = true;

  std::vector<std::string> warnings;
  const app::core::Settings parsed = app::core::parseSettings(app::core::formatSettings(settings), warnings);
  CHECK(warnings.empty());
  CHECK_EQ(parsed.enginePath, settings.enginePath);
  CHECK_EQ(parsed.outputDirectory, settings.outputDirectory);
  CHECK_EQ(parsed.quality, settings.quality);
  CHECK_EQ(parsed.threads, settings.threads);
  CHECK_EQ(parsed.verbose, settings.verbose);
}

void corruptSettingsFallBackAndWarn() {
  const std::vector<std::string> lines{
      "quality=92",
      "quality=not-a-number",
      "quality=500",
      "threads=-4",
      "verbose=maybe",
      "unknownKey=1",
      "this line has no equals sign",
  };
  std::vector<std::string> warnings;
  const app::core::Settings parsed = app::core::parseSettings(lines, warnings);
  // The good line survived; the bad ones fell back to the defaults.
  CHECK_EQ(parsed.quality, 92);
  CHECK_EQ(parsed.threads, 0);
  CHECK_EQ(parsed.verbose, false);
  // Every rejected line is reported, so the user is never silently reset.
  CHECK(warnings.size() >= 5);
}

void validationRejectsNonsense() {
  app::core::Settings settings;
  std::string error;

  settings.quality = 0;
  CHECK(!settings.validate(error));
  CHECK(!error.empty());

  settings.quality = 101;
  CHECK(!settings.validate(error));

  settings.quality = 50;
  settings.threads = -1;
  CHECK(!settings.validate(error));

  settings.threads = 0;
  CHECK(settings.validate(error));
  CHECK(error.empty());
}

// ---- the shared argv builder: the GUI and the CLI must not drift apart.

void thePortsBuildTheSameArgv() {
  // The GUI fills the options from its widgets; the CLI fills them from its
  // arguments. Both then call the SAME builder, so the two ports cannot
  // disagree about what the engine is asked to do.
  app::core::EngineOptions options;
  options.program = "myapp-engine";
  options.input = "input.gif";
  options.output = "input.gif.out.partial";
  options.quality = 92;
  options.threads = 4;
  options.verbose = true;

  const auto fromTheBuilder = app::core::buildEngineCommand(options).argv();

  // The CLI's own route: parse a command line, then fill the same options.
  const std::vector<std::string> args{
      "--engine", "myapp-engine", "--quality", "92", "--threads", "4",
      "--verbose", "--output", "input.gif.out.partial", "input.gif"};
  app::core::CliOptions parsed;
  std::string error;
  CHECK(app::core::parseCliOptions(args, parsed, error));
  CHECK(error.empty());

  app::core::EngineOptions fromTheCli;
  fromTheCli.program = parsed.enginePath;
  fromTheCli.input = parsed.inputPath;
  fromTheCli.output = parsed.outputPath;
  fromTheCli.quality = parsed.quality;
  fromTheCli.threads = parsed.threads;
  fromTheCli.verbose = parsed.verbose;

  const auto fromTheCliArgv = app::core::buildEngineCommand(fromTheCli).argv();

  CHECK_EQ(fromTheCliArgv.size(), fromTheBuilder.size());
  for (size_t i = 0; i < fromTheBuilder.size() && i < fromTheCliArgv.size(); ++i) {
    CHECK_EQ(fromTheCliArgv[i], fromTheBuilder[i]);
  }
  // And the shape itself: program, --quality 92, --threads 4, --verbose,
  // --output <pending>, input — nine tokens, input last.
  CHECK_EQ(fromTheBuilder.size(), static_cast<size_t>(9));
  CHECK_EQ(fromTheBuilder.back(), std::string("input.gif"));
  // The engine is told to write to the PENDING path, never the final one.
  CHECK(fromTheBuilder[6] == "--output");
  CHECK(fromTheBuilder[7] == "input.gif.out.partial");
}

// ---- the CLI contract: unknown options and bad values never exit 0.

void unknownCliOptionIsAUsageError() {
  app::core::CliOptions options;
  std::string error;
  CHECK(!app::core::parseCliOptions({"--wat", "input.gif"}, options, error));
  CHECK(!error.empty());
  CHECK(error.find("--wat") != std::string::npos);
}

void malformedCliValuesAreUsageErrors() {
  app::core::CliOptions options;
  std::string error;

  CHECK(!app::core::parseCliOptions({"--quality", "not-a-number", "in.gif"}, options, error));
  CHECK(!app::core::parseCliOptions({"--quality", "500", "in.gif"}, options, error));
  CHECK(!app::core::parseCliOptions({"--threads", "many", "in.gif"}, options, error));
  CHECK(!app::core::parseCliOptions({"--timeout", "0", "in.gif"}, options, error));
  CHECK(!app::core::parseCliOptions({"--engine"}, options, error));
  // No input file at all.
  CHECK(!app::core::parseCliOptions({}, options, error));
  // Two input files.
  CHECK(!app::core::parseCliOptions({"a.gif", "b.gif"}, options, error));
}

void goodCliOptionsParse() {
  app::core::CliOptions options;
  std::string error;
  CHECK(app::core::parseCliOptions({"in.gif"}, options, error));
  CHECK_EQ(options.inputPath, std::string("in.gif"));
  // The default output is derived, not empty.
  CHECK_EQ(options.outputPath, std::string("in.gif.out"));
  CHECK_EQ(options.quality, 85);
  CHECK_EQ(options.threads, 0);
  CHECK_EQ(options.verbose, false);

  CHECK(app::core::parseCliOptions({"--threads", "auto", "in.gif"}, options, error));
  CHECK_EQ(options.threads, 0);
  CHECK(app::core::parseCliOptions({"--threads", "8", "in.gif"}, options, error));
  CHECK_EQ(options.threads, 8);
}

void theExitCodeContractIsStable() {
  // Every port maps its outcome onto THESE numbers.
  CHECK_EQ(app::core::exitCodeFor(false, false, true), 0);
  CHECK_EQ(app::core::exitCodeFor(false, false, false), 1);
  CHECK_EQ(app::core::exitCodeFor(true, false, false), 3);
  CHECK_EQ(app::core::exitCodeFor(false, true, false), 4);
  // "Engine missing" outranks "timed out": a run that never started cannot
  // have timed out.
  CHECK_EQ(app::core::exitCodeFor(true, true, false), 3);
  CHECK_EQ(static_cast<int>(app::core::ExitCode::Usage), 2);
}

// ---- the engine lookup: explicit order, and the source is reported.

void engineDiscoveryFollowsTheOrder() {
  const auto temporary = std::filesystem::temp_directory_path() / "myapp-engine-test";
  std::error_code ec;
  std::filesystem::create_directories(temporary, ec);
  const auto engineFile = temporary / "myapp-engine";
  {
    std::ofstream out(engineFile, std::ios::binary);
    out << "#!/bin/sh\n";
  }

  // 1. An explicit override wins.
  const app::core::EngineLocation byOverride =
      app::core::locateEngine(engineFile.string(), temporary.string());
  CHECK(byOverride.found());
  CHECK_EQ(byOverride.source, std::string("override"));
  CHECK(byOverride.path.find("myapp-engine") != std::string::npos);

  // 2. Next to the app.
  const app::core::EngineLocation nextToTheApp =
      app::core::locateEngine("", temporary.string());
  CHECK(nextToTheApp.found());
  CHECK_EQ(nextToTheApp.source, std::string("next-to-the-app"));

  // 3. A missing override is reported as missing — it must NOT silently
  //    fall through to another engine.
  const app::core::EngineLocation missing =
      app::core::locateEngine((temporary / "nope").string(), temporary.string());
  CHECK(!missing.found());

  // 4. Nothing anywhere.
  const app::core::EngineLocation nowhere = app::core::locateEngine("", "/nonexistent-directory");
  CHECK(!nowhere.found());

  std::filesystem::remove_all(temporary, ec);
}

/// A crash is a crash on every platform, and an ordinary nonzero exit is
/// a failure. The Windows NTSTATUS range is the case that used to be
/// missed: masking 0xC0000005 with & 0xff yields 5, which reads like an
/// ordinary error code (references/subprocess-engine.md §5).
void crashClassificationIsPlatformIndependent() {
  CHECK(app::core::classifyEngineOutcome(0, false) == app::core::EngineOutcome::Completed);
  CHECK(app::core::classifyEngineOutcome(1, false) == app::core::EngineOutcome::Failed);
  CHECK(app::core::classifyEngineOutcome(255, false) == app::core::EngineOutcome::Failed);

  // The platform said it died abnormally.
  CHECK(app::core::classifyEngineOutcome(0, true) == app::core::EngineOutcome::Crashed);
  CHECK(app::core::classifyEngineOutcome(1, true) == app::core::EngineOutcome::Crashed);

  // An NTSTATUS, even when the platform did not flag it.
  CHECK(app::core::isCrashStatusCode(static_cast<int>(0xC0000005u)));
  CHECK(app::core::isCrashStatusCode(static_cast<int>(0xC0000409u)));
  CHECK(app::core::classifyEngineOutcome(static_cast<int>(0xC0000005u), false) ==
        app::core::EngineOutcome::Crashed);
  CHECK(app::core::classifyEngineOutcome(static_cast<int>(0xC0000409u), false) ==
        app::core::EngineOutcome::Crashed);

  // Ordinary codes are NOT crashes, however large.
  CHECK(!app::core::isCrashStatusCode(5));
  CHECK(!app::core::isCrashStatusCode(127));
  CHECK(!app::core::isCrashStatusCode(0x7FFFFFFFu));
  CHECK(!app::core::isCrashStatusCode(static_cast<int>(0xD0000000u)));
  CHECK(!app::core::isCrashStatusCode(static_cast<int>(0xE0000000u)));

  // The masking trap: the low byte of an NTSTATUS must never decide.
  CHECK(app::core::classifyEngineOutcome(static_cast<int>(0xC0000005u), false) !=
        app::core::EngineOutcome::Completed);

  CHECK(std::string(app::core::describeEngineOutcome(app::core::EngineOutcome::Crashed)) ==
        "crashed");
}

}  // namespace

int main() {
  std::fprintf(stderr, "== core: argv builder\n");
  argvIsAList();
  emptyValuesEmitNothing();
  autoThreadsIsTheBareFlag();
  displayQuotesWhatNeedsQuoting();
  displayNeverInventsAShellString();

  std::fprintf(stderr, "== core: settings\n");
  settingsRoundTrip();
  corruptSettingsFallBackAndWarn();
  validationRejectsNonsense();

  std::fprintf(stderr, "== core: the shared contract\n");
  crashClassificationIsPlatformIndependent();
  thePortsBuildTheSameArgv();
  unknownCliOptionIsAUsageError();
  malformedCliValuesAreUsageErrors();
  goodCliOptionsParse();
  theExitCodeContractIsStable();
  engineDiscoveryFollowsTheOrder();

  std::fprintf(stderr, "== SUMMARY %d checks, %d failures\n", g_checks, g_fails);
  return g_fails == 0 ? 0 : 1;
}
