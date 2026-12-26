// main.cpp — the GUI entry point.
//
// Deliberately small. It installs the logging handler, creates the window and
// runs the event loop. Everything else lives in MainWindow so it can be
// driven by the offscreen harness.

#include <QApplication>
#include <QStandardPaths>

#include "app/version.h"
#include "logging.h"
#include "ui/MainWindow.h"

int main(int argc, char* argv[]) {
  QApplication app(argc, argv);
  app.setApplicationName(QStringLiteral("MyApp"));
  app.setApplicationVersion(QString::fromLatin1(app::version::string));

  // The log file lives in the user's data directory; the ring buffer keeps
  // the last lines in memory for the crash record (crash-diagnosis.md §5).
  const QString logPath = QStandardPaths::writableLocation(QStandardPaths::AppDataLocation) +
                          QStringLiteral("/myapp.log");
  app::Logging::install(logPath);

  app::ui::MainWindow window;
  window.resize(880, 560);
  window.show();

  const int code = app.exec();
  app::Logging::flush();
  return code;
}
