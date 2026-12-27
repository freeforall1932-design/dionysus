// MainWindow.cpp — the shell's behaviour.
//
// Read this next to references/subprocess-engine.md: every rule it states
// has a counterpart here.
//
// The central invariant: **one run reports exactly one outcome.** Cancel and
// timeout set a latch BEFORE the child is killed; the child's `finished`
// handler then only cleans up. Without that, the kill inside the cancel path
// re-enters `finished`, reports "failed" a second time, and races the
// promotion of the partial output file.

#include "ui/MainWindow.h"

#include "core/EngineOutcome.h"

#ifdef Q_OS_WIN
#  include <windows.h>  // CREATE_NO_WINDOW, STARTUPINFO
#endif

#include <QCheckBox>
#include <QCoreApplication>
#include <QDir>
#include <QFile>
#include <QFileInfo>
#include <QGridLayout>
#include <QLabel>
#include <QLineEdit>
#include <QPlainTextEdit>
#include <QPushButton>
#include <QSpinBox>

namespace app::ui {

namespace {

/// Milliseconds the engine may run before the watchdog terminates it.
constexpr int kWatchdogMs = 30000;

/// Milliseconds between `terminate()` and `kill()`.
constexpr int kKillGraceMs = 2000;

/// Milliseconds we wait for a killed child to be reaped before giving up on
/// its exit notification.
constexpr int kReapMs = 2000;

/// The engine's own exit code for "the input could not be handled".
constexpr int kEngineRefused = 2;

}  // namespace

MainWindow::MainWindow(QWidget* parent) : QWidget(parent) {
  setObjectName(QStringLiteral("mainWindow"));
  setWindowTitle(QStringLiteral("MyApp"));
  buildUi();

  watchdogMs_ = kWatchdogMs;

  createRunObjects(activeGeneration_);
}

void MainWindow::createRunObjects(quint64 generation) {
  process_ = new QProcess(this);
  process_->setObjectName(QStringLiteral("engineProcess"));
  process_->setProcessChannelMode(QProcess::SeparateChannels);
  // A GUI app must not flash a console window for the child on Windows.
#ifdef Q_OS_WIN
  process_->setCreateProcessArgumentsModifier(
      [](QProcess::CreateProcessArguments* args) { args->flags |= CREATE_NO_WINDOW; });
#endif

  // Each run gets its own process and timers. The captured generation makes a
  // queued signal from an older run harmless even if Qt delivers it after the
  // next run has started.
  QProcess* runProcess = process_;
  connect(runProcess, &QProcess::readyReadStandardOutput, this,
          [this, runProcess, generation] {
            if (runProcess != process_ || generation != activeGeneration_) return;
            appendLog(QString::fromUtf8(runProcess->readAllStandardOutput()));
          });
  connect(runProcess, &QProcess::readyReadStandardError, this,
          [this, runProcess, generation] {
            if (runProcess != process_ || generation != activeGeneration_) return;
            appendLog(QString::fromUtf8(runProcess->readAllStandardError()));
          });
  // Both connections are required. `finished` alone misses FailedToStart,
  // which never emits `finished` at all — the run would hang in "busy".
  connect(runProcess, qOverload<int, QProcess::ExitStatus>(&QProcess::finished), this,
          [this, runProcess, generation](int exitCode, QProcess::ExitStatus status) {
            if (runProcess != process_ || generation != activeGeneration_) return;
            onProcessFinished(exitCode, status);
          });
  connect(runProcess, &QProcess::errorOccurred, this,
          [this, runProcess, generation](QProcess::ProcessError error) {
            if (runProcess != process_ || generation != activeGeneration_) return;
            onProcessError(error);
          });
  // A cancel or a timeout that arrives while the child is still STARTING is
  // applied here: stopping a process that has not begun to run is not
  // guaranteed to do anything.
  connect(runProcess, &QProcess::started, this, [this, runProcess, generation] {
    if (runProcess != process_ || generation != activeGeneration_) return;
    applyStopToStartedProcess();
  });

  watchdog_ = new QTimer(this);
  watchdog_->setObjectName(QStringLiteral("watchdog"));
  watchdog_->setSingleShot(true);
  connect(watchdog_, &QTimer::timeout, this, [this, generation] {
    if (generation == activeGeneration_) onTimeout();
  });

  // The escalation ladder: terminate -> (grace) -> kill -> (reap bound).
  killGraceTimer_ = new QTimer(this);
  killGraceTimer_->setObjectName(QStringLiteral("killGraceTimer"));
  killGraceTimer_->setSingleShot(true);
  connect(killGraceTimer_, &QTimer::timeout, this, [this, generation] {
    if (generation == activeGeneration_) onKillGraceExpired();
  });

  reapTimer_ = new QTimer(this);
  reapTimer_->setObjectName(QStringLiteral("reapTimer"));
  reapTimer_->setSingleShot(true);
  connect(reapTimer_, &QTimer::timeout, this, [this, generation] {
    if (generation == activeGeneration_) onReapExpired();
  });
}

bool MainWindow::clearRunObjects() {
  if (process_ && process_->state() != QProcess::NotRunning) return false;
  if (process_) {
    QObject::disconnect(process_, nullptr, this, nullptr);
    process_->deleteLater();
  }
  for (QTimer* timer : {watchdog_, killGraceTimer_, reapTimer_}) {
    if (!timer) continue;
    timer->stop();
    QObject::disconnect(timer, nullptr, this, nullptr);
    timer->deleteLater();
  }
  process_ = nullptr;
  watchdog_ = nullptr;
  killGraceTimer_ = nullptr;
  reapTimer_ = nullptr;
  return true;
}

MainWindow::~MainWindow() {
  if (process_ && process_->state() != QProcess::NotRunning) {
    process_->kill();
    process_->waitForFinished(2000);  // ql-allow QL003: bounded reap at destruction, 2 s
  }
}

void MainWindow::buildUi() {
  auto* layout = new QGridLayout(this);

  engineEdit_ = new QLineEdit(this);
  engineEdit_->setObjectName(QStringLiteral("enginePathEdit"));
  engineEdit_->setPlaceholderText(QStringLiteral("Engine path (leave empty to auto-detect)"));

  inputEdit_ = new QLineEdit(this);
  inputEdit_->setObjectName(QStringLiteral("inputPathEdit"));
  inputEdit_->setPlaceholderText(QStringLiteral("Input file"));

  outputEdit_ = new QLineEdit(this);
  outputEdit_->setObjectName(QStringLiteral("outputPathEdit"));
  outputEdit_->setPlaceholderText(QStringLiteral("Output file (leave empty to derive)"));

  qualitySpin_ = new QSpinBox(this);
  qualitySpin_->setObjectName(QStringLiteral("qualitySpin"));
  qualitySpin_->setRange(1, 100);
  qualitySpin_->setValue(85);

  threadsSpin_ = new QSpinBox(this);
  threadsSpin_->setObjectName(QStringLiteral("threadsSpin"));
  threadsSpin_->setRange(0, 64);
  threadsSpin_->setSpecialValueText(QStringLiteral("auto"));
  threadsSpin_->setValue(0);

  verboseCheck_ = new QCheckBox(QStringLiteral("Verbose"), this);
  verboseCheck_->setObjectName(QStringLiteral("verboseCheck"));

  runButton_ = new QPushButton(QStringLiteral("Run"), this);
  runButton_->setObjectName(QStringLiteral("runButton"));
  connect(runButton_, &QPushButton::clicked, this, &MainWindow::onRunClicked);

  cancelButton_ = new QPushButton(QStringLiteral("Cancel"), this);
  cancelButton_->setObjectName(QStringLiteral("cancelButton"));
  cancelButton_->setEnabled(false);
  connect(cancelButton_, &QPushButton::clicked, this, &MainWindow::onCancelClicked);

  statusLabel_ = new QLabel(QStringLiteral("Ready."), this);
  statusLabel_->setObjectName(QStringLiteral("statusLabel"));

  commandPane_ = new QPlainTextEdit(this);
  commandPane_->setObjectName(QStringLiteral("commandPane"));
  commandPane_->setReadOnly(true);
  commandPane_->setMaximumHeight(90);

  logPane_ = new QPlainTextEdit(this);
  logPane_->setObjectName(QStringLiteral("logPane"));
  logPane_->setReadOnly(true);

  int row = 0;
  layout->addWidget(new QLabel(QStringLiteral("Engine"), this), row, 0);
  layout->addWidget(engineEdit_, row++, 1);
  layout->addWidget(new QLabel(QStringLiteral("Input"), this), row, 0);
  layout->addWidget(inputEdit_, row++, 1);
  layout->addWidget(new QLabel(QStringLiteral("Output"), this), row, 0);
  layout->addWidget(outputEdit_, row++, 1);
  layout->addWidget(new QLabel(QStringLiteral("Quality"), this), row, 0);
  layout->addWidget(qualitySpin_, row++, 1);
  layout->addWidget(new QLabel(QStringLiteral("Threads"), this), row, 0);
  layout->addWidget(threadsSpin_, row++, 1);
  layout->addWidget(verboseCheck_, row++, 1);
  layout->addWidget(runButton_, row, 0);
  layout->addWidget(cancelButton_, row++, 1);
  layout->addWidget(statusLabel_, row++, 1);
  layout->addWidget(new QLabel(QStringLiteral("Command"), this), row, 0);
  layout->addWidget(commandPane_, row++, 1);
  layout->addWidget(new QLabel(QStringLiteral("Log"), this), row, 0);
  layout->addWidget(logPane_, row++, 1);
}

void MainWindow::setWatchdogMs(int milliseconds) {
  // A non-positive deadline would fire on the next event-loop turn, which is
  // never what a caller means; keep the default instead.
  watchdogMs_ = milliseconds > 0 ? milliseconds : kWatchdogMs;
}

QString MainWindow::locateEngine(const QString& overridePath) const {
  // Order: explicit override -> next to the binary -> PATH. The rule lives in
  // the Qt-free core, so the CLI finds the engine the same way.
  const core::EngineLocation location =
      core::locateEngine(overridePath.toStdString(),
                          QCoreApplication::applicationDirPath().toStdString());
  if (!location.found()) return QString();
  return QDir::toNativeSeparators(QString::fromStdString(location.path));
}

core::Command MainWindow::buildCommand(const QString& enginePath, const QString& inputPath,
                                        const QString& outputPath) const {
  // The GUI and the CLI build the argv through the SAME core function, so
  // the two ports cannot drift apart.
  core::EngineOptions options;
  options.program = enginePath.toStdString();
  options.input = inputPath.toStdString();
  options.output = outputPath.toStdString();
  options.quality = qualitySpin_->value();
  options.threads = threadsSpin_->value();
  options.verbose = verboseCheck_->isChecked();
  return core::buildEngineCommand(options);
}

void MainWindow::onRunClicked() {
  if (busy_ || (process_ && process_->state() != QProcess::NotRunning)) return;

  const QString input = inputEdit_->text().trimmed();
  if (input.isEmpty()) {
    statusLabel_->setText(QStringLiteral("Choose an input file first."));
    return;
  }
  startRun(input);
}

void MainWindow::startRun(const QString& inputPath) {
  if (busy_ || !clearRunObjects()) return;
  ++activeGeneration_;
  createRunObjects(activeGeneration_);

  // A fresh run: clear the latch and allow exactly one new report. This
  // happens FIRST, so that even the "engine not found" path — which never
  // starts a process — reports exactly once.
  latch_ = Outcome::None;
  lastOutcome_ = Outcome::None;
  settled_ = false;

  const QString engine = locateEngine(engineEdit_->text().trimmed());
  if (engine.isEmpty()) {
    // A discovery failure is not a process failure: nothing was started.
    settle(Outcome::Failed,
           QStringLiteral("Engine not found. Set its path or put it next to the app."));
    return;
  }

  // Derive the output path, but never overwrite a previous good output
  // directly: the new file is written to a temporary path first.
  QString output = outputEdit_->text().trimmed();
  if (output.isEmpty()) {
    QFileInfo info(inputPath);
    output = info.absolutePath() + QLatin1Char('/') + info.completeBaseName() +
              QStringLiteral(".out");
  }
  previousOutputPath_ = output;
  pendingOutputPath_ = output + QStringLiteral(".partial");

  // A stale partial from an earlier crash must not be mistaken for this
  // run's output.
  QFile::remove(pendingOutputPath_);
  pendingSnapshot_ = snapshotOutput(pendingOutputPath_);

  const core::Command command = buildCommand(engine, inputPath, pendingOutputPath_);
  commandPane_->setPlainText(QString::fromStdString(command.display()));

  // argv is a LIST. Nothing is passed through a shell.
  const auto engineArgv = command.argv();
  process_->setProgram(QString::fromStdString(engineArgv.front()));
  QStringList arguments;
  arguments.reserve(static_cast<qsizetype>(engineArgv.size()) - 1);
  for (size_t i = 1; i < engineArgv.size(); ++i) {
    arguments << QString::fromStdString(engineArgv[i]);
  }
  process_->setArguments(arguments);

  setBusy(true);
  statusLabel_->setText(QStringLiteral("Running…"));
  process_->start();
  watchdog_->start(watchdogMs_);
}

void MainWindow::onProcessFinished(int exitCode, QProcess::ExitStatus status) {
  watchdog_->stop();
  killGraceTimer_->stop();
  reapTimer_->stop();
  setBusy(false);

  // A latch means the run was already decided (cancel or timeout). The
  // finished handler now only cleans up — it must not report a second time,
  // and it must not promote anything.
  if (latch_ != Outcome::None) {
    QFile::remove(pendingOutputPath_);
    settle(latch_, latchMessage(latch_));
    return;
  }

  // The classification is the shared one: the GUI and the CLI must not
  // disagree about what a crash is, and on Windows a crash is an NTSTATUS
  // rather than a signal (references/subprocess-engine.md §5).
  const app::core::EngineOutcome outcome =
      app::core::classifyEngineOutcome(exitCode, status == QProcess::CrashExit);

  if (outcome == app::core::EngineOutcome::Crashed) {
    QFile::remove(pendingOutputPath_);
    settle(Outcome::Crashed, QStringLiteral("The engine crashed. The previous output was kept."));
    return;
  }

  if (outcome == app::core::EngineOutcome::Failed) {
    QFile::remove(pendingOutputPath_);
    const QString message =
        exitCode == kEngineRefused
            ? QStringLiteral("The engine refused the input. The previous output was kept.")
            : QStringLiteral("The engine failed (exit %1). The previous output was kept.").arg(exitCode);
    settle(Outcome::Failed, message);
    return;
  }

  QString error;
  if (!verifyOutput(pendingOutputPath_, error)) {
    QFile::remove(pendingOutputPath_);
    settle(Outcome::Failed,
           QStringLiteral("The engine reported success but produced no usable output (%1).")
               .arg(error));
    return;
  }

  QString promotionError;
  if (!promoteOutput(pendingOutputPath_, previousOutputPath_, promotionError)) {
    settle(Outcome::Failed,
           QStringLiteral("Could not move the finished output into place (%1).")
               .arg(promotionError));
    return;
  }

  settle(Outcome::Succeeded, QStringLiteral("Done."));
}

void MainWindow::onProcessError(QProcess::ProcessError error) {
  // Crashed is reported by `finished` with CrashExit, so it is not handled
  // here; handling both would report the same run twice.
  if (error != QProcess::FailedToStart) return;

  watchdog_->stop();
  killGraceTimer_->stop();
  reapTimer_->stop();
  setBusy(false);
  QFile::remove(pendingOutputPath_);
  settle(Outcome::Failed, QStringLiteral("The engine could not be started."));
}

void MainWindow::onTimeout() {
  if (!process_ || process_->state() == QProcess::NotRunning) {
    // The child already exited and its own `finished` handler is still
    // queued: that handler reports the real outcome. A timeout must never
    // overwrite a success that really happened.
    return;
  }
  // Latch FIRST: the terminate below can re-enter `finished`.
  latch_ = Outcome::TimedOut;
  appendLog(QStringLiteral("Watchdog deadline reached: terminating the engine."));
  applyStopToStartedProcess();
  killGraceTimer_->start(kKillGraceMs);
}

void MainWindow::applyStopToStartedProcess() {
  if (!process_ || process_->state() == QProcess::NotRunning) return;
  if (process_->state() == QProcess::Starting) {
    // The `started` handler applies the stop once the child is really up.
    return;
  }
  if (latch_ == Outcome::Cancelled) {
    process_->kill();
    reapTimer_->start(kReapMs);
  } else if (latch_ == Outcome::TimedOut) {
    process_->terminate();
  }
}

void MainWindow::onKillGraceExpired() {
  if (!process_ || process_->state() == QProcess::NotRunning) return;
  appendLog(QStringLiteral("The engine ignored the terminate request: killing it."));
  process_->kill();
  reapTimer_->start(kReapMs);
}

void MainWindow::onReapExpired() {
  if (!process_) return;
  if (process_->state() == QProcess::NotRunning) {
    // The exit notification may still be queued. It is safe to unlock because
    // the next run gets new process/timer objects and a new generation. If no
    // stop was latched, leave the outcome to that notification rather than
    // inventing a timeout for a process that may have succeeded.
    setBusy(false);
    if (latch_ != Outcome::None) {
      QFile::remove(pendingOutputPath_);
      settle(latch_, latchMessage(latch_));
    }
    return;
  }

  // A reap can only be armed by a stop in normal operation. If a stale or
  // synthetic timer arrives without one, latch the reported timeout before
  // settling so a later exit cannot promote a partial output.
  if (latch_ == Outcome::None) latch_ = Outcome::TimedOut;
  const Outcome outcome = latch_;
  QFile::remove(pendingOutputPath_);

  // Do not let a still-running child overlap a new run. Report the decided
  // outcome, but keep the run button locked until finished/reaped. Cancel stays
  // available so the user can repeat the kill request.
  appendLog(QStringLiteral(
      "The engine did not report its exit; keeping the run locked until it exits."));
  settle(outcome, latchMessage(outcome));
}

void MainWindow::onCancelClicked() {
  if (!busy_) return;
  watchdog_->stop();
  killGraceTimer_->stop();
  reapTimer_->stop();

  // Latch FIRST: the kill below can re-enter `finished`.
  latch_ = Outcome::Cancelled;
  if (process_ && process_->state() != QProcess::NotRunning) {
    // The reap is bounded: the partial file is removed when the child is
    // gone. If the child is still STARTING, the `started` handler kills it
    // and starts the same bound.
    applyStopToStartedProcess();
  } else {
    setBusy(false);
    QFile::remove(pendingOutputPath_);
  }
  settle(Outcome::Cancelled, latchMessage(Outcome::Cancelled));
}

void MainWindow::setBusy(bool busy) {
  busy_ = busy;
  runButton_->setEnabled(!busy);
  cancelButton_->setEnabled(busy);
  // The destination is locked while a run is in flight: the planned target
  // was captured at launch and must not change under the engine.
  engineEdit_->setEnabled(!busy);
  inputEdit_->setEnabled(!busy);
  outputEdit_->setEnabled(!busy);
}

void MainWindow::appendLog(const QString& text) {
  if (text.isEmpty()) return;
  logPane_->appendPlainText(text.trimmed());
}

MainWindow::OutputSnapshot MainWindow::snapshotOutput(const QString& path) const {
  OutputSnapshot snapshot;
  const QFileInfo info(path);
  if (!info.exists() || !info.isFile()) return snapshot;
  snapshot.existed = true;
  snapshot.size = info.size();
  snapshot.modified = info.lastModified();
  return snapshot;
}

bool MainWindow::verifyOutput(const QString& path, QString& error) const {
  const QFileInfo info(path);
  if (!info.exists()) {
    error = QStringLiteral("no output file was produced");
    return false;
  }
  if (!info.isFile()) {
    error = QStringLiteral("the output is not a regular file");
    return false;
  }
  if (info.size() == 0) {
    error = QStringLiteral("the output file is empty");
    return false;
  }
  // The file must be new or changed by this run. Filesystem timestamps have
  // a granularity, so a rewrite within the same tick at the same size is not
  // detected — a known limitation, stated rather than hidden.
  if (!snapshotOutput(path).differsFrom(pendingSnapshot_)) {
    error = QStringLiteral("the output was not changed by the run");
    return false;
  }
  error.clear();
  return true;
}

bool MainWindow::promoteOutput(const QString& from, const QString& to, QString& error) const {
  error.clear();
  // Renaming onto an existing file fails on Windows, and deleting the old
  // file first would destroy the previous good output if the rename then
  // failed. So the old file is moved aside and put back on failure.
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
    if (hadPrevious) QFile::rename(backup, to);  // put the old output back
    error = QStringLiteral("the finished output could not be moved into place");
    return false;
  }
  if (hadPrevious) QFile::remove(backup);
  return true;
}

void MainWindow::settle(Outcome outcome, const QString& message) {
  if (settled_) return;  // exactly one report per run
  settled_ = true;
  lastOutcome_ = outcome;
  statusLabel_->setText(message);
  emit runOutcomeChanged(outcome);
  emit runFinished(message);
}

QString MainWindow::latchMessage(Outcome outcome) {
  if (outcome == Outcome::Cancelled) {
    return QStringLiteral("Cancelled. The previous output was kept.");
  }
  return QStringLiteral("The engine timed out. The previous output was kept.");
}

}  // namespace app::ui
