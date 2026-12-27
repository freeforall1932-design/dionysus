// main_cli.cpp — the command-line port of the app.
//
// The GUI is the first port; this is the second. Both:
//   * build the engine argv through core::buildEngineCommand,
//   * write to a PENDING path and promote it only after exit 0 AND
//     verification (references/subprocess-engine.md §6),
//   * use the same exit-code contract (core::ExitCode).
//
// Everything that defines the contract — argument parsing, the argv, the exit
// codes, the engine lookup — lives in the Qt-free core and is covered by
// test_core. This file is the only Qt-dependent part: it needs a process
// runner.

#include <QCoreApplication>
#include <QEventLoop>
#include <QFile>
#include <QFileInfo>
#include <QProcess>
#include <QString>
#include <QStringList>
#include <QTextStream>
#include <QTimer>

#include <string>
#include <vector>

#include "core/CliOptions.h"
#include "core/EngineOutcome.h"
#include "core/Command.h"
#include "core/EngineDiscovery.h"

namespace {

/// Move `from` onto `to`, keeping the old `to` if the move fails.
bool promote(const QString& from, const QString& to, QString& error) {
  error.clear();
  const QString backup = to + QStringLiteral(".previous");
  const bool hadPrevious = QFile::exists(to);
  if (hadPrevious) {
    QFile::remove(backup);
    if (!QFile::rename(to, backup)) {
      error = QStringLiteral("the previous output could not be set aside");
      return false;
    }
  }
  if (!QFile::rename(from, to)) {
    if (hadPrevious) QFile::rename(backup, to);
    error = QStringLiteral("the finished output could not be moved into place");
    return false;
  }
  if (hadPrevious) QFile::remove(backup);
  return true;
}

}  // namespace

int main(int argc, char* argv[]) {
  QCoreApplication app(argc, argv);

  const QString programName = QFileInfo(QString::fromLocal8Bit(argv[0])).fileName();

  std::vector<std::string> args;
  args.reserve(static_cast<size_t>(argc > 0 ? argc - 1 : 0));
  for (int i = 1; i < argc; ++i) args.emplace_back(argv[i]);

  app::core::CliOptions options;
  std::string parseError;
  if (!app::core::parseCliOptions(args, options, parseError)) {
    QTextStream(stderr) << programName << ": " << QString::fromStdString(parseError) << "\n\n"
                         << QString::fromStdString(app::core::cliUsage(programName.toStdString()));
    return static_cast<int>(app::core::ExitCode::Usage);
  }
  if (options.helpRequested) {
    QTextStream(stdout) << QString::fromStdString(app::core::cliUsage(programName.toStdString()));
    return static_cast<int>(app::core::ExitCode::Ok);
  }

  // ---- find the engine, and say which rule won
  const std::string appDir = QCoreApplication::applicationDirPath().toStdString();
  const app::core::EngineLocation engine =
      app::core::locateEngine(options.enginePath, appDir);
  if (!engine.found()) {
    QTextStream(stderr) << programName << ": engine not found";
    if (!options.enginePath.empty()) {
      QTextStream(stderr) << " at '" << QString::fromStdString(options.enginePath) << "'";
    }
    QTextStream(stderr) << "\n";
    return static_cast<int>(app::core::ExitCode::EngineMissing);
  }
  QTextStream(stdout) << programName << ": engine " << QString::fromStdString(engine.path)
                       << " (from " << QString::fromStdString(engine.source) << ")\n";

  // ---- stage the output: the engine writes to a pending path
  const QString finalPath = QString::fromStdString(options.outputPath);
  const QString pendingPath = finalPath + QStringLiteral(".partial");
  QFile::remove(pendingPath);

  app::core::EngineOptions engineOptions;
  engineOptions.program = engine.path;
  engineOptions.input = options.inputPath;
  engineOptions.output = pendingPath.toStdString();
  engineOptions.quality = options.quality;
  engineOptions.threads = options.threads;
  engineOptions.verbose = options.verbose;

  const app::core::Command command = app::core::buildEngineCommand(engineOptions);
  const auto engineArgv = command.argv();
  QTextStream(stdout) << programName << ": " << QString::fromStdString(command.display()) << "\n";

  QProcess process;
  process.setProgram(QString::fromStdString(engineArgv.front()));
  QStringList arguments;
  arguments.reserve(static_cast<qsizetype>(engineArgv.size()) - 1);
  for (size_t i = 1; i < engineArgv.size(); ++i) {
    arguments << QString::fromStdString(engineArgv[i]);
  }
  process.setArguments(arguments);
  process.setProcessChannelMode(QProcess::MergedChannels);

  // `finished` alone misses FailedToStart, which never emits it. Both are
  // connected (references/subprocess-engine.md §4).
  //
  // The lambda's parameter is not named "error": that would shadow the
  // outer `parseError`-style variable, which -Wshadow (and -Werror) rejects.
  QProcess::ProcessError processError = QProcess::UnknownError;
  QObject::connect(&process, &QProcess::errorOccurred, &process,
                   [&processError](QProcess::ProcessError kind) { processError = kind; });

  process.start();

  if (!process.waitForStarted(10000)) {
    QTextStream(stderr) << programName << ": the engine could not be started\n";
    QFile::remove(pendingPath);
    return static_cast<int>(app::core::ExitCode::EngineMissing);
  }
  if (processError == QProcess::FailedToStart) {
    QTextStream(stderr) << programName << ": the engine could not be started\n";
    QFile::remove(pendingPath);
    return static_cast<int>(app::core::ExitCode::EngineMissing);
  }

  // ---- the watchdog, and the wait
  QEventLoop loop;
  QTimer watchdog;
  watchdog.setSingleShot(true);
  bool timedOut = false;
  QObject::connect(&process, &QProcess::finished, &loop, &QEventLoop::quit);
  QObject::connect(&watchdog, &QTimer::timeout, &process, [&] {
    timedOut = true;
    QTextStream(stderr) << programName << ": the engine timed out\n";
    process.kill();
  });
  watchdog.start(options.timeoutSeconds * 1000);
  loop.exec();

  if (timedOut) {
    QFile::remove(pendingPath);
    return static_cast<int>(app::core::ExitCode::TimedOut);
  }

  // The shared classification: a crash is a crash on every platform, and
  // an ordinary nonzero exit is a failure, never a crash
  // (references/subprocess-engine.md §5).
  const QProcess::ExitStatus exitStatus = process.exitStatus();
  const int exitCode = process.exitCode();
  const app::core::EngineOutcome outcome =
      app::core::classifyEngineOutcome(exitCode, exitStatus == QProcess::CrashExit);
  if (outcome == app::core::EngineOutcome::Crashed) {
    QTextStream(stderr) << programName << ": the engine crashed\n";
    QFile::remove(pendingPath);
    return static_cast<int>(app::core::ExitCode::EngineFailed);
  }
  if (outcome == app::core::EngineOutcome::Failed) {
    QTextStream(stderr) << programName << ": the engine failed (exit " << exitCode << ")\n";
    QFile::remove(pendingPath);
    return static_cast<int>(app::core::ExitCode::EngineFailed);
  }

  // ---- verify, then promote
  const QFileInfo produced(pendingPath);
  if (!produced.exists() || !produced.isFile() || produced.size() == 0) {
    QTextStream(stderr) << programName << ": the engine reported success but produced no usable output\n";
    QFile::remove(pendingPath);
    return static_cast<int>(app::core::ExitCode::EngineFailed);
  }
  QString promotionError;
  if (!promote(pendingPath, finalPath, promotionError)) {
    QTextStream(stderr) << programName << ": " << promotionError << "\n";
    QFile::remove(pendingPath);
    return static_cast<int>(app::core::ExitCode::EngineFailed);
  }

  QTextStream(stdout) << programName << ": wrote " << finalPath << "\n";
  return static_cast<int>(app::core::ExitCode::Ok);
}
