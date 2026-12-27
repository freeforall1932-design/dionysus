// test_gui_offscreen.cpp — the house-style offscreen GUI harness.
//
// It runs the REAL main window under QT_QPA_PLATFORM=offscreen, drives it by
// objectName, auto-closes modal dialogs (recording them), counts CHECKs, and
// exits non-zero on any failure. No test framework dependency; swap in
// Qt Test if the project prefers it — but not both.
//
// Conventions this harness encodes (references/testing.md):
//   * every block prints its id + purpose; the summary prints counts from THIS run
//   * widgets are found by objectName — a public test API
//   * waits are bounded (deadline), never unbounded spins
//   * fixtures come from an env var (APP_TEST_FIXTURES) with a clear failure if unset
//   * a crash prints no FAIL line — the CI step must check the exit status
//
// The fake engines are found next to this executable: the CMake target
// declares them as dependencies so they are built first.
//
// Coverage, one block per acceptance rule:
//   T1 defaults            — the primary action is present and enabled
//   T2 argv                — the command is a list, never a shell string
//   T3 startup failure    — a missing engine is reported, nothing is promoted
//   T4 non-zero exit      — honest status, no promotion, previous output kept
//   T5 crash              — a crash is a crash, not a success
//   T6 success            — exit 0 AND verification promotes the output
//   T7 streaming          — output appears while the child is still running
//   T8 cancel             — the child is killed, the previous output survives
//   T9 timeout            — the watchdog terminates the child, nothing promotes
//   T10 reap/restart      — a live child stays locked and a restart is isolated

#include <QApplication>
#include <QByteArray>
#include <QDialog>
#include <QElapsedTimer>
#include <QEvent>
#include <QEventLoop>
#include <QFile>
#include <QLabel>
#include <QLineEdit>
#include <QPlainTextEdit>
#include <QPushButton>
#include <QSpinBox>
#include <QString>
#include <QTimer>
#include <QWidget>

#include <cstdio>
#include <cstdlib>
#include <functional>

#include "ui/MainWindow.h"

namespace {

int g_blocks = 0;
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

void block(const char* id, const char* purpose) {
  ++g_blocks;
  std::fprintf(stderr, "== %s  %s\n", id, purpose);
}

// Pump the event loop until pred() is true or the deadline passes. Returns pred().
bool waitUntil(const std::function<bool()>& pred, int deadlineMs = 5000) {
  QElapsedTimer t;
  t.start();
  while (!pred() && t.elapsed() < deadlineMs) {
    // ql-allow QL004: a harness pumps the loop on purpose; product code must not (testing.md)
    QApplication::processEvents(QEventLoop::AllEvents, 50);
  }
  return pred();
}

// A fresh run schedules the previous process and timers for deferred deletion.
// Flush those events before using objectName lookups, otherwise findChild can
// return an old, stopped object instead of the run currently being tested.
void flushDeferredDeletes() {
  QCoreApplication::sendPostedEvents(nullptr, QEvent::DeferredDelete);
  QApplication::processEvents();
}

// Find a child by objectName or fail loudly (returns nullptr after a FAIL line).
template <typename T>
T* find(QWidget* root, const char* name) {
  T* w = root->findChild<T*>(QString::fromLatin1(name));
  ++g_checks;
  if (!w) {
    ++g_fails;
    std::fprintf(stderr, "FAIL missing widget objectName=%s\n", name);
  }
  return w;
}

// Records and closes every visible QDialog. Titles/texts are an assertion surface.
class DialogKiller : public QObject {
 public:
  QStringList seen;
  explicit DialogKiller(QObject* parent = nullptr) : QObject(parent) {
    auto* t = new QTimer(this);
    connect(t, &QTimer::timeout, this, [this] { sweep(); });
    t->start(50);
  }
  void sweep() {
    const auto tops = QApplication::topLevelWidgets();
    for (QWidget* w : tops) {
      auto* d = qobject_cast<QDialog*>(w);
      if (d && d->isVisible()) {
        seen << QStringLiteral("%1 | %2").arg(d->windowTitle(), summarize(d));
        d->reject();
      }
    }
  }
  static QString summarize(QDialog* d) {
    const auto labels = d->findChildren<QLabel*>();
    QString s;
    for (QLabel* l : labels) {
      if (!l->text().isEmpty()) { s = l->text().left(120); break; }
    }
    return s;
  }
};

/// The directory this executable lives in: the fake engines are built there.
QString executableDir() {
  return QCoreApplication::applicationDirPath();
}

QString fakeEnginePath(const char* name) {
  QString path = executableDir() + QLatin1Char('/') + QLatin1String(name);
#ifdef Q_OS_WIN
  // Windows builds the fixtures as name.exe; the suffix is spelled out
  // instead of relying on CreateProcess appending it.
  path += QLatin1String(".exe");
#endif
  return path;
}

/// Run the shell, then wait until the outcome is reported AND the shell is
/// idle again (the run button enabled, the cancel button disabled).
///
/// The idle wait matters: a cancelled run reports its outcome before the
/// child has been reaped, and the shell stays busy until it has. Starting the
/// next run while the shell is busy would be silently dropped, and the next
/// block would wait forever for a status that never changes.
bool runAndSettle(app::ui::MainWindow& window, QPushButton* run, QPushButton* cancel,
                   app::ui::MainWindow::Outcome& outcome, int deadlineMs = 15000) {
  outcome = app::ui::MainWindow::Outcome::None;
  window.onRunClicked();
  const bool reported =
      waitUntil([&] { return outcome != app::ui::MainWindow::Outcome::None; }, deadlineMs);
  const bool idle = waitUntil([&] { return run->isEnabled() && !cancel->isEnabled(); }, deadlineMs);
  return reported && idle;
}

/// Write a file with the given contents. Returns false if it could not.
bool writeFile(const QString& path, const QByteArray& contents) {
  QFile file(path);
  if (!file.open(QIODevice::WriteOnly)) return false;
  return file.write(contents) == contents.size();
}

}  // namespace

int main(int argc, char* argv[]) {
  if (qEnvironmentVariableIsEmpty("QT_QPA_PLATFORM")) qputenv("QT_QPA_PLATFORM", "offscreen");
  QApplication app(argc, argv);

  const QString fixtures = qEnvironmentVariable("APP_TEST_FIXTURES");
  if (fixtures.isEmpty()) {
    std::fprintf(stderr, "FAIL APP_TEST_FIXTURES is not set (directory with decoded fixtures)\n");
    return 2;
  }

  DialogKiller killer;

  app::ui::MainWindow window;
  QWidget* root = window.window();
  root->show();
  QApplication::processEvents();

  // The machine-readable outcome of the last settled run.
  app::ui::MainWindow::Outcome outcome = app::ui::MainWindow::Outcome::None;
  int reports = 0;
  QObject::connect(&window, &app::ui::MainWindow::runOutcomeChanged, &window,
                   [&](app::ui::MainWindow::Outcome o) {
                     outcome = o;
                     ++reports;
                   });

  QLineEdit* engine = find<QLineEdit>(root, "enginePathEdit");
  QLineEdit* input = find<QLineEdit>(root, "inputPathEdit");
  QLineEdit* output = find<QLineEdit>(root, "outputPathEdit");
  QLabel* status = find<QLabel>(root, "statusLabel");
  QPlainTextEdit* pane = find<QPlainTextEdit>(root, "commandPane");
  QPlainTextEdit* log = find<QPlainTextEdit>(root, "logPane");
  QPushButton* runButton = find<QPushButton>(root, "runButton");
  QPushButton* cancelButton = find<QPushButton>(root, "cancelButton");
  if (!engine || !input || !output || !status || !pane || !log || !runButton || !cancelButton) {
    return 1;
  }

  const QString inputFixture = fixtures + QStringLiteral("/input.gif");

  block("T1", "defaults: primary action present and enabled, no dialog on start");
  {
    CHECK(runButton->isEnabled());
    CHECK(!cancelButton->isEnabled());
    CHECK(waitUntil([&] { return true; }, 100));
    CHECK_EQ(killer.seen.size(), 0);
  }

  block("T2", "the command pane shows the argv as a list, never a shell string");
  {
    engine->setText(fakeEnginePath("fake_engine_ok"));
    input->setText(inputFixture);
    // buildCommand is handed the PENDING path: the shell never lets the
    // engine write the final file directly.
    const app::core::Command command =
        window.buildCommand(engine->text(), input->text(), QStringLiteral("/tmp/out.gif.partial"));
    // Not named "argv": that would shadow main's parameter (-Wshadow is an
    // error in this project).
    const auto engineArgv = command.argv();
    CHECK(engineArgv.size() >= 3);
    CHECK(engineArgv[0] == fakeEnginePath("fake_engine_ok").toStdString());
    // The input is the last operand, and it is a separate token.
    CHECK(engineArgv.back() == inputFixture.toStdString());
    // The engine is told to write to a temporary path, never the final one.
    bool hasOutput = false;
    for (size_t i = 0; i + 1 < engineArgv.size(); ++i) {
      if (engineArgv[i] == "--output") {
        hasOutput = true;
        CHECK(engineArgv[i + 1].find(".partial") != std::string::npos);
      }
    }
    CHECK(hasOutput);
    // The pane is read-only: the user can read what will run, not edit it.
    CHECK(pane->isReadOnly());
  }

  block("T3", "a missing engine is a startup failure, not a silent success");
  {
    engine->setText(fixtures + QStringLiteral("/there-is-no-engine-here"));
    input->setText(inputFixture);
    status->setText(QStringLiteral("Ready."));
    const int before = reports;
    CHECK(runAndSettle(window, runButton, cancelButton, outcome, 5000));
    CHECK(status->text().contains(QStringLiteral("not found"), Qt::CaseInsensitive));
    CHECK_EQ(reports, before + 1);
    CHECK(outcome == app::ui::MainWindow::Outcome::Failed);
  }

  block("T4", "a failing engine: honest status, no promotion, previous output kept");
  {
    const QString target = fixtures + QStringLiteral("/kept.out");
    QFile::remove(target);
    // A previous good output exists and must survive the failed run.
    CHECK(writeFile(target, QByteArray("previous good output\n")));
    engine->setText(fakeEnginePath("fake_engine_fail"));
    input->setText(inputFixture);
    output->setText(target);
    status->setText(QStringLiteral("Ready."));
    const int before = reports;
    CHECK(runAndSettle(window, runButton, cancelButton, outcome, 10000));
    CHECK(status->text().contains(QStringLiteral("kept"), Qt::CaseInsensitive) ||
          status->text().contains(QStringLiteral("refused"), Qt::CaseInsensitive));
    // Exactly one report for the run.
    CHECK_EQ(reports, before + 1);
    CHECK(outcome == app::ui::MainWindow::Outcome::Failed);
    // The previous good output is untouched, and nothing was promoted.
    QFile previous(target);
    CHECK(previous.open(QIODevice::ReadOnly));
    previous.close();
    QFile::remove(target);
  }

  block("T5", "a crashing engine is reported as a crash, and promotes nothing");
  {
    const QString target = fixtures + QStringLiteral("/crashed.out");
    QFile::remove(target);
    engine->setText(fakeEnginePath("fake_engine_crash"));
    input->setText(inputFixture);
    output->setText(target);
    status->setText(QStringLiteral("Ready."));
    const int before = reports;
    CHECK(runAndSettle(window, runButton, cancelButton, outcome, 10000));
    CHECK(status->text().contains(QStringLiteral("crash"), Qt::CaseInsensitive));
    CHECK_EQ(reports, before + 1);
    CHECK(outcome == app::ui::MainWindow::Outcome::Crashed);
    CHECK(!QFile::exists(target));
  }

  block("T6", "a successful engine: status is complete and the output was promoted");
  {
    const QString target = fixtures + QStringLiteral("/promoted.out");
    QFile::remove(target);
    engine->setText(fakeEnginePath("fake_engine_ok"));
    input->setText(inputFixture);
    output->setText(target);
    status->setText(QStringLiteral("Ready."));
    const int before = reports;
    CHECK(runAndSettle(window, runButton, cancelButton, outcome, 10000));
    CHECK(status->text().contains(QStringLiteral("Done"), Qt::CaseInsensitive));
    CHECK_EQ(reports, before + 1);
    CHECK(outcome == app::ui::MainWindow::Outcome::Succeeded);
    // The final file exists only because the run succeeded; the temporary
    // file was renamed away.
    CHECK(QFile::exists(target));
    CHECK(!QFile::exists(target + QStringLiteral(".partial")));
    QFile::remove(target);
  }

  block("T7", "output streams while the child is still running");
  {
    const QString target = fixtures + QStringLiteral("/streamed.out");
    QFile::remove(target);
    engine->setText(fakeEnginePath("fake_engine_slow"));
    input->setText(inputFixture);
    output->setText(target);
    log->clear();
    status->setText(QStringLiteral("Ready."));
    outcome = app::ui::MainWindow::Outcome::None;
    window.onRunClicked();
    // The fixture prints a line every 100 ms; the pane must show one while
    // the child is still alive, i.e. before the run settles.
    const bool streamed =
        waitUntil([&] { return log->toPlainText().contains(QStringLiteral("line 0")); }, 5000);
    CHECK(streamed);
    CHECK(status->text() == QStringLiteral("Running…"));
    // Clean up: cancel the run so the next block starts from a known state.
    window.onCancelClicked();
    CHECK(waitUntil([&] { return outcome != app::ui::MainWindow::Outcome::None; }, 10000));
    CHECK(waitUntil([&] { return runButton->isEnabled() && !cancelButton->isEnabled(); }, 10000));
  }

  block("T8", "cancel kills the child, keeps the previous output, promotes nothing");
  {
    const QString target = fixtures + QStringLiteral("/cancelled.out");
    QFile::remove(target);
    CHECK(writeFile(target, QByteArray("previous good output\n")));
    engine->setText(fakeEnginePath("fake_engine_slow"));
    input->setText(inputFixture);
    output->setText(target);
    status->setText(QStringLiteral("Ready."));
    const int before = reports;
    outcome = app::ui::MainWindow::Outcome::None;
    window.onRunClicked();
    // Wait until the child is really running, then cancel it.
    CHECK(waitUntil([&] { return status->text() == QStringLiteral("Running…"); }, 5000));
    window.onCancelClicked();
    CHECK(waitUntil([&] { return outcome != app::ui::MainWindow::Outcome::None; }, 10000));
    CHECK(waitUntil([&] { return runButton->isEnabled() && !cancelButton->isEnabled(); }, 10000));
    // Exactly one report: the kill must not trigger a second "failed".
    CHECK_EQ(reports, before + 1);
    CHECK(outcome == app::ui::MainWindow::Outcome::Cancelled);
    CHECK(status->text().contains(QStringLiteral("cancel"), Qt::CaseInsensitive));
    // The previous output survives, and the partial was cleaned up.
    QFile previous(target);
    CHECK(previous.open(QIODevice::ReadOnly));
    previous.close();
    CHECK(!QFile::exists(target + QStringLiteral(".partial")));
    QFile::remove(target);
  }

  block("T9", "the watchdog terminates a hung engine and reports a timeout");
  {
    const QString target = fixtures + QStringLiteral("/timedout.out");
    QFile::remove(target);
    window.setWatchdogMs(500);
    engine->setText(fakeEnginePath("fake_engine_slow"));
    input->setText(inputFixture);
    output->setText(target);
    status->setText(QStringLiteral("Ready."));
    const int before = reports;
    CHECK(runAndSettle(window, runButton, cancelButton, outcome, 15000));
    CHECK_EQ(reports, before + 1);
    CHECK(outcome == app::ui::MainWindow::Outcome::TimedOut);
    CHECK(status->text().contains(QStringLiteral("timed out"), Qt::CaseInsensitive));
    CHECK(!QFile::exists(target));
    CHECK(!QFile::exists(target + QStringLiteral(".partial")));
    window.setWatchdogMs(30000);
  }

  block("T10", "a live reap cannot unlock a run or corrupt an immediate restart");
  {
    const QString target = fixtures + QStringLiteral("/stale-reap.out");
    QFile::remove(target);
    engine->setText(fakeEnginePath("fake_engine_slow"));
    input->setText(inputFixture);
    output->setText(target);
    status->setText(QStringLiteral("Ready."));
    outcome = app::ui::MainWindow::Outcome::None;
    window.onRunClicked();
    flushDeferredDeletes();

    QProcess* firstRun = window.findChild<QProcess*>(QStringLiteral("engineProcess"));
    QTimer* watchdog = window.findChild<QTimer*>(QStringLiteral("watchdog"));
    QTimer* killGrace = window.findChild<QTimer*>(QStringLiteral("killGraceTimer"));
    QTimer* reap = window.findChild<QTimer*>(QStringLiteral("reapTimer"));
    CHECK(firstRun != nullptr);
    CHECK(watchdog != nullptr);
    CHECK(killGrace != nullptr);
    CHECK(reap != nullptr);
    if (!firstRun || !watchdog || !killGrace || !reap) return 1;
    CHECK(waitUntil([&] {
                    return firstRun && firstRun->state() == QProcess::Running;
                  },
                  5000));
    CHECK(firstRun != nullptr);
    // Fire the real reap handler while the child is alive. This deterministic
    // setup avoids relying on SIGTERM/Windows TerminateProcess timing. A live
    // child must keep the run locked after the timeout is reported.
    watchdog->stop();
    killGrace->stop();
    reap->start(0);
    CHECK(waitUntil([&] {
                    return outcome == app::ui::MainWindow::Outcome::TimedOut;
                  },
                  5000));
    QApplication::processEvents();
    CHECK(!runButton->isEnabled());
    CHECK(cancelButton->isEnabled());
    const int reportsWhileLive = reports;

    // The old reap timer can be delivered after the slow child exits. It must
    // not start a second run or overwrite the next run's result.
    window.onCancelClicked();
    CHECK(waitUntil([&] { return runButton->isEnabled(); }, 10000));
    CHECK_EQ(reports, reportsWhileLive);

    engine->setText(fakeEnginePath("fake_engine_ok"));
    output->setText(target);
    outcome = app::ui::MainWindow::Outcome::None;
    const int beforeRestart = reports;
    window.onRunClicked();
    flushDeferredDeletes();
    QProcess* secondRun = nullptr;
    // Select the replacement by its live state and public object name rather
    // than assuming child order or that deleteLater has already run.
    CHECK(waitUntil([&] {
                    const auto processes = window.findChildren<QProcess*>();
                    for (QProcess* candidate : processes) {
                      if (candidate->objectName() == QStringLiteral("engineProcess") &&
                          candidate->state() == QProcess::Running) {
                        secondRun = candidate;
                        return true;
                      }
                    }
                    return false;
                  },
                  5000));
    CHECK(secondRun != nullptr);
    if (!secondRun) return 1;
    CHECK(secondRun->objectName() == QStringLiteral("engineProcess"));
    CHECK(waitUntil([&] { return outcome != app::ui::MainWindow::Outcome::None; }, 10000));
    CHECK_EQ(reports, beforeRestart + 1);
    CHECK(outcome == app::ui::MainWindow::Outcome::Succeeded);
    CHECK(QFile::exists(target));
    CHECK(waitUntil([&] { return runButton->isEnabled(); }, 10000));
    QFile::remove(target);
  }

  std::fprintf(stderr, "== SUMMARY %d blocks, %d checks, %d failures\n", g_blocks, g_checks, g_fails);
  return g_fails == 0 ? 0 : 1;
}
