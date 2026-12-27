"""Main window: top mode tabs + status bar. Pattern inspired by SubTranslator (MIT)."""
from __future__ import annotations

from PySide6.QtWidgets import (
    QHBoxLayout,
    QLabel,
    QMainWindow,
    QPushButton,
    QStackedWidget,
    QStatusBar,
    QVBoxLayout,
    QWidget,
)

from ..settings import AppSettings
from .listen_tab import ListenTab
from .settings_dialog import SettingsDialog
from .subtitles_tab import SubtitlesTab
from .dub_tab import DubTab


class MainWindow(QMainWindow):
    def __init__(self, settings: AppSettings) -> None:
        super().__init__()
        self.settings = settings
        self.setWindowTitle("Foreign → English Subtitle Studio  0.1.0")
        self.resize(1080, 720)

        central = QWidget()
        self.setCentralWidget(central)
        root = QVBoxLayout(central)
        root.setContentsMargins(12, 10, 12, 8)
        root.setSpacing(8)

        top = QHBoxLayout()
        self.mode_buttons: dict[str, QPushButton] = {}
        modes = [
            ("subtitles", "Subtitles", "Translate SRT/VTT into natural English"),
            ("listen", "Listen", "Live / near-live speech translation (M2)"),
            ("dub", "Dub", "Batch English voice-over for local video (P3)"),
        ]
        for key, label, tip in modes:
            b = QPushButton(label)
            b.setCheckable(True)
            b.setToolTip(tip)
            b.setMinimumWidth(110)
            self.mode_buttons[key] = b
            top.addWidget(b)
        top.addStretch(1)
        settings_btn = QPushButton("Settings…")
        settings_btn.clicked.connect(self._open_settings)
        top.addWidget(settings_btn)
        root.addLayout(top)

        self.stack = QStackedWidget()
        self.subtitles_tab = SubtitlesTab(self.settings)
        self.listen_tab = ListenTab()
        self.dub_tab = DubTab()
        self.stack.addWidget(self.subtitles_tab)  # 0
        self.stack.addWidget(self.listen_tab)  # 1
        self.stack.addWidget(self.dub_tab)  # 2
        root.addWidget(self.stack, 1)

        order = ["subtitles", "listen", "dub"]
        for i, key in enumerate(order):
            self.mode_buttons[key].clicked.connect(
                lambda _checked=False, idx=i: self._show(idx)
            )
        self._show(0)

        sb = QStatusBar()
        sb.showMessage(
            "Mock provider active — no API key required. "
            "See Settings to choose Gemini live subtitle translation (API key required)."
        )
        self.setStatusBar(sb)

    def _show(self, index: int) -> None:
        self.stack.setCurrentIndex(index)
        for i, btn in enumerate(self.mode_buttons.values()):
            btn.setChecked(i == index)

    def _open_settings(self) -> None:
        dlg = SettingsDialog(self.settings, self)
        if dlg.exec():
            self.settings.save()
            self.subtitles_tab.apply_settings(self.settings)
            self.statusBar().showMessage("Settings saved.", 4000)
