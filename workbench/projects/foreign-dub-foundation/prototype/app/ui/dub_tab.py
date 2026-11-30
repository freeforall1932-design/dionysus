"""Dub tab — placeholder for P3 batch generic-voice English dub."""
from __future__ import annotations

from PySide6.QtWidgets import QLabel, QVBoxLayout, QWidget


class DubTab(QWidget):
    def __init__(self) -> None:
        super().__init__()
        layout = QVBoxLayout(self)
        label = QLabel(
            "<b>Dub (P3) — not built yet.</b><br><br>"
            "Planned pipeline:<br>"
            "subtitles or ASR → translate per utterance → TTS per segment → "
            "fit timeline → mix English track (original kept).<br><br>"
            "MVP uses one generic voice. No voice cloning or lip-sync. "
            "Blocked on M0 + M1 success."
        )
        label.setWordWrap(True)
        layout.addWidget(label)
        layout.addStretch(1)
