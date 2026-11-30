from __future__ import annotations

import sys


def main() -> int:
    # Import Qt only when launching the GUI so unit tests stay headless-safe.
    from PySide6.QtWidgets import QApplication

    from .settings import AppSettings
    from .ui.main_window import MainWindow

    app = QApplication(sys.argv)
    app.setApplicationName("Foreign English Subtitle Studio")
    settings = AppSettings.load()
    win = MainWindow(settings)
    win.show()
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
