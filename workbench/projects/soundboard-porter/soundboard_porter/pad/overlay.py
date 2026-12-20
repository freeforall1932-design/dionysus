"""PySide6 overlay pad: frameless, always-on-top sound list.

Windows-only UI; imported lazily by __main__. run. All behaviour is
delegated — this file only renders rows and forwards clicks/hotkey actions.
"""

from __future__ import annotations

from typing import Callable

from PySide6.QtCore import QPoint, Qt, QTimer
from PySide6.QtWidgets import (
    QHBoxLayout,
    QLabel,
    QListWidget,
    QListWidgetItem,
    QPushButton,
    QVBoxLayout,
    QWidget,
)


class PadWindow(QWidget):
    def __init__(
        self,
        rows,  # list[SoundRow]
        slot_keys: dict[int, str],  # slot -> combo display ("f1")
        on_play: Callable[[int], None],
        on_quit: Callable[[], None],
        get_status: Callable[[], dict],
    ):
        super().__init__()
        self.on_play = on_play
        self.on_quit = on_quit
        self.get_status = get_status
        self._drag_offset: QPoint | None = None

        self.setWindowFlags(
            Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.WindowStaysOnTopHint
            | Qt.WindowType.Tool
        )
        self.setWindowTitle("soundboard-porter pad")

        root = QVBoxLayout(self)
        root.setContentsMargins(8, 8, 8, 8)
        root.setSpacing(6)

        title = QHBoxLayout()
        heading = QLabel("<b>soundboard pad</b>")
        close_btn = QPushButton("✕")
        close_btn.setFixedWidth(28)
        close_btn.clicked.connect(self.on_quit)
        title.addWidget(heading)
        title.addStretch(1)
        title.addWidget(close_btn)
        root.addLayout(title)

        self.listw = QListWidget()
        self.listw.setFixedWidth(300)
        for row in rows:
            key = slot_keys.get(row.slot, "")
            emoji = f"{row.emoji} " if row.emoji else ""
            state = "" if row.exists else "  [missing file]"
            item = QListWidgetItem(f"{key:<6} {emoji}{row.name}{state}")
            item.setData(Qt.ItemDataRole.UserRole, row.slot)
            if not row.exists:
                item.setFlags(item.flags() & ~Qt.ItemFlag.ItemIsEnabled)
            self.listw.addItem(item)
        self.listw.itemClicked.connect(self._clicked)
        root.addWidget(self.listw)

        self.status = QLabel("starting…")
        self.status.setWordWrap(True)
        root.addWidget(self.status)

        self._timer = QTimer(self)
        self._timer.setInterval(200)
        self._timer.timeout.connect(self._refresh)
        self._timer.start()

    def _clicked(self, item: QListWidgetItem) -> None:
        slot = item.data(Qt.ItemDataRole.UserRole)
        if isinstance(slot, int):
            self.on_play(slot)

    def _refresh(self) -> None:
        try:
            state = self.get_status()
        except Exception as error:  # noqa: BLE001 - never kill the UI on status
            self.status.setText(f"status error: {error}")
            return
        if state.get("quit"):
            self.close()
            return
        playing = "PLAYING" if state.get("playing") else "idle"
        mic = "mic ok" if state.get("has_mic") else "MIC OFF"
        duck = " (mic ducked)" if state.get("ducking") else ""
        xruns = state.get("xruns", 0)
        last = state.get("last") or ""
        self.status.setText(
            f"{playing}{duck} · {mic} · cable: {state.get('playback', '?')}\n"
            f"xruns: {xruns} · {last}"
        )

    # frameless drag
    def mousePressEvent(self, event) -> None:  # noqa: ANN001
        if event.button() == Qt.MouseButton.LeftButton:
            self._drag_offset = event.globalPosition().toPoint() - self.frameGeometry().topLeft()
            event.accept()
        else:
            super().mousePressEvent(event)

    def mouseMoveEvent(self, event) -> None:  # noqa: ANN001
        if self._drag_offset is not None and event.buttons() & Qt.MouseButton.LeftButton:
            self.move(event.globalPosition().toPoint() - self._drag_offset)
            event.accept()
        else:
            super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event) -> None:  # noqa: ANN001
        self._drag_offset = None
        super().mouseReleaseEvent(event)
