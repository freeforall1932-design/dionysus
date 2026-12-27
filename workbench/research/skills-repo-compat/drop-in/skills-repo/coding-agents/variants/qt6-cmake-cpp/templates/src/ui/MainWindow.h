// MainWindow.h — the Qt Widgets shell that drives the engine.
//
// What this skeleton demonstrates, in the order the references insist on:
//   * the argv is BUILT, never typed as a string, and shown in a read-only
//     command pane (subprocess-engine.md §2);
//   * the engine is located by an explicit order: override -> next to the
//     binary -> PATH, and the winner is reported (§3);
//   * BOTH `finished` and `errorOccurred` are connected, because
//     FailedToStart never emits `finished` (§4);
//   * stdout/stderr are drained continuously, not at the end (§4);
//   * a watchdog terminates, then kills, then reaps, then reports "timed
//     out" — never "failed" and never "complete" (§4);
//   * the output is written to a temporary path and promoted only after exit
//     0 AND output verification (§6);
//   * cancelling kills the child and keeps the previous good output (§6).
//
// Every widget the harness touches has a stable objectName. Those names are
// a public test API (testing.md §3): a redesign may move and restyle freely,
// but renaming one breaks the harness.
//
// ONE run reports ONE outcome. Cancel and timeout are *latches*: they are set
// before the child is killed, and the child's own `finished` handler then only
// cleans up. Without that latch the synchronous kill in the cancel path would
// re-enter `finished`, report "failed", and — worse — a second report would
// race the promotion of a partial file (references/subprocess-engine.md §7).

#pragma once

#include <QDateTime>
#include <QProcess>
#include <QString>
#include <QTimer>
#include <QWidget>

#include "core/Command.h"
#include "core/EngineDiscovery.h"
#include "core/Settings.h"

class QCheckBox;
class QLabel;
class QLineEdit;
class QPlainTextEdit;
class QPushButton;
class QSpinBox;

namespace app::ui {

class MainWindow : public QWidget {
  Q_OBJECT

 public:
  /// The outcome vocabulary. This is the machine-readable contract; the
  /// status label carries the same information as prose.
  enum class Outcome {
    None,       ///< no run has settled yet
    Succeeded,  ///< exit 0 AND the output verified AND the promotion worked
    Failed,     ///< the engine refused, failed, or wrote nothing usable
    Crashed,    ///< the engine died on a signal
    Cancelled,  ///< the user cancelled
    TimedOut,   ///< the watchdog deadline passed
  };
  Q_ENUM(Outcome)

  explicit MainWindow(QWidget* parent = nullptr);
  ~MainWindow() override;

  /// The command that WOULD run for the given paths and the current widget
  /// values. Public so the harness can assert on it without running anything.
  core::Command buildCommand(const QString& enginePath, const QString& inputPath,
                              const QString& outputPath) const;

  /// Where the engine was found, and why. Empty when it was not found.
  QString locateEngine(const QString& overridePath) const;

  /// The watchdog deadline in milliseconds. The harness lowers it so the
  /// timeout path can be exercised in seconds instead of half a minute.
  void setWatchdogMs(int milliseconds);
  int watchdogMs() const { return watchdogMs_; }

  /// The outcome of the most recent settled run.
  Outcome lastOutcome() const { return lastOutcome_; }

 public slots:
  void onRunClicked();
  void onCancelClicked();

 signals:
  /// Emitted exactly once per run, with the same text as the status label.
  void runFinished(const QString& status);
  /// Emitted alongside runFinished, carrying the machine-readable outcome.
  void runOutcomeChanged(Outcome outcome);

 private:
  /// What the previous output looked like before the launch, so a run that
  /// claims success without touching the file can be detected (§6.2).
  struct OutputSnapshot {
    bool existed = false;
    qint64 size = 0;
    QDateTime modified;

    bool differsFrom(const OutputSnapshot& other) const {
      return existed != other.existed || size != other.size || modified != other.modified;
    }
  };

  void buildUi();
  void createRunObjects(quint64 generation);
  bool clearRunObjects();
  void startRun(const QString& inputPath);
  void onProcessFinished(int exitCode, QProcess::ExitStatus status);
  void onProcessError(QProcess::ProcessError error);
  void onTimeout();
  void onKillGraceExpired();
  void onReapExpired();
  void applyStopToStartedProcess();
  void setBusy(bool busy);
  void appendLog(const QString& text);
  bool verifyOutput(const QString& path, QString& error) const;
  bool promoteOutput(const QString& from, const QString& to, QString& error) const;
  OutputSnapshot snapshotOutput(const QString& path) const;
  void settle(Outcome outcome, const QString& message);
  static QString latchMessage(Outcome outcome);

  QLineEdit* engineEdit_ = nullptr;
  QLineEdit* inputEdit_ = nullptr;
  QLineEdit* outputEdit_ = nullptr;
  QSpinBox* qualitySpin_ = nullptr;
  QSpinBox* threadsSpin_ = nullptr;
  QCheckBox* verboseCheck_ = nullptr;
  QPushButton* runButton_ = nullptr;
  QPushButton* cancelButton_ = nullptr;
  QLabel* statusLabel_ = nullptr;
  QPlainTextEdit* commandPane_ = nullptr;
  QPlainTextEdit* logPane_ = nullptr;

  QProcess* process_ = nullptr;
  QTimer* watchdog_ = nullptr;
  QTimer* killGraceTimer_ = nullptr;
  QTimer* reapTimer_ = nullptr;
  quint64 activeGeneration_ = 0;
  QString pendingOutputPath_;
  QString previousOutputPath_;
  OutputSnapshot pendingSnapshot_;
  Outcome latch_ = Outcome::None;
  Outcome lastOutcome_ = Outcome::None;
  int watchdogMs_ = 0;
  bool busy_ = false;
  bool settled_ = true;
};

}  // namespace app::ui
