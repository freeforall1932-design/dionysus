"""Settings dialog: provider, quality, local API key."""
from __future__ import annotations

from PySide6.QtWidgets import (
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QFormLayout,
    QLineEdit,
    QVBoxLayout,
    QLabel,
)

from ..settings import AppSettings


class SettingsDialog(QDialog):
    def __init__(self, settings: AppSettings, parent=None) -> None:
        super().__init__(parent)
        self.setWindowTitle("Settings")
        self.setMinimumWidth(420)
        self.settings = settings

        form = QFormLayout()
        self.provider = QComboBox()
        self.provider.addItem("Mock (offline)", "mock")
        self.provider.addItem("Gemini (M0 gate)", "gemini")
        idx = self.provider.findData(settings.provider)
        if idx >= 0:
            self.provider.setCurrentIndex(idx)
        form.addRow("Translation provider", self.provider)

        self.quality = QComboBox()
        self.quality.addItems(["low", "medium", "high"])
        self.quality.setCurrentText(settings.quality)
        form.addRow("Quality", self.quality)

        self.target = QLineEdit(settings.target_language)
        self.target.setPlaceholderText("en")
        form.addRow("Target language", self.target)

        self.api_key = QLineEdit(settings.gemini_api_key)
        self.api_key.setEchoMode(QLineEdit.EchoMode.Password)
        self.api_key.setPlaceholderText("GEMINI_API_KEY (stored locally only)")
        form.addRow("Gemini API key", self.api_key)

        note = QLabel(
            "Keys stay in ~/.foreign-dub-foundation/settings.json on this machine. "
            "Never commit keys. Free-tier Gemini content may be used to improve "
            "Google products — confirm in docs before sending private media."
        )
        note.setWordWrap(True)

        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Save
            | QDialogButtonBox.StandardButton.Cancel
        )
        buttons.accepted.connect(self._accept)
        buttons.rejected.connect(self.reject)

        root = QVBoxLayout(self)
        root.addLayout(form)
        root.addWidget(note)
        root.addWidget(buttons)

    def _accept(self) -> None:
        self.settings.provider = self.provider.currentData()
        self.settings.quality = self.quality.currentText()
        self.settings.target_language = self.target.text().strip() or "en"
        self.settings.gemini_api_key = self.api_key.text().strip()
        self.accept()
