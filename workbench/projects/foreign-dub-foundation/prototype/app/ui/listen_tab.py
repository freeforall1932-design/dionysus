"""Listen tab — placeholder for M2 Live Interpreter (Gemini Live Translate)."""
from __future__ import annotations

from PySide6.QtWidgets import QLabel, QVBoxLayout, QWidget


class ListenTab(QWidget):
    def __init__(self) -> None:
        super().__init__()
        layout = QVBoxLayout(self)
        label = QLabel(
            "<b>Listen (M2) — not built yet.</b><br><br>"
            "Planned pipeline:<br>"
            "local file → resample 16 kHz mono PCM → "
            "<code>gemini-3.5-live-translate-preview</code> (verify in M0) → "
            "24 kHz English audio + optional transcript.<br><br>"
            "Start with a local file before Windows system-audio capture. "
            "Expect a few seconds of lag — near-live voice-over, not a studio dub."
        )
        label.setWordWrap(True)
        layout.addWidget(label)
        layout.addStretch(1)
