"""Subtitles tab: open → bilingual table → translate → export."""
from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QComboBox,
    QFileDialog,
    QHBoxLayout,
    QLabel,
    QMessageBox,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from ..cues import SubtitleDocument
from ..providers import (
    ProviderError,
    TranslationRequest,
    get_provider,
)
from ..review import overrun_message
from ..settings import AppSettings
from ..subtitle_io import (
    load_subtitle_file,
    save_subtitle_file,
    validate_cue_integrity,
)


class SubtitlesTab(QWidget):
    def __init__(self, settings: AppSettings) -> None:
        super().__init__()
        self.settings = settings
        self.doc: SubtitleDocument | None = None

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)

        bar = QHBoxLayout()
        self.open_btn = QPushButton("Open SRT/VTT…")
        self.open_btn.clicked.connect(self._open)
        bar.addWidget(self.open_btn)

        self.sample_btn = QPushButton("Load sample")
        self.sample_btn.clicked.connect(self._load_sample)
        bar.addWidget(self.sample_btn)

        self.provider_box = QComboBox()
        self.provider_box.addItem("Mock (offline)", "mock")
        self.provider_box.addItem("Gemini (needs key + M0)", "gemini")
        bar.addWidget(QLabel("Provider:"))
        bar.addWidget(self.provider_box)

        self.quality_box = QComboBox()
        self.quality_box.addItems(["low", "medium", "high"])
        self.quality_box.setCurrentText(settings.quality)
        bar.addWidget(QLabel("Quality:"))
        bar.addWidget(self.quality_box)

        self.translate_btn = QPushButton("Translate to English")
        self.translate_btn.clicked.connect(self._translate)
        self.translate_btn.setEnabled(False)
        bar.addWidget(self.translate_btn)

        self.export_btn = QPushButton("Export…")
        self.export_btn.clicked.connect(self._export)
        self.export_btn.setEnabled(False)
        bar.addWidget(self.export_btn)

        self.export_mode = QComboBox()
        self.export_mode.addItem("English only", "target_only")
        self.export_mode.addItem("Bilingual", "bilingual")
        self.export_mode.addItem("Source only", "source_only")
        bar.addWidget(QLabel("Export:"))
        bar.addWidget(self.export_mode)
        bar.addStretch(1)
        layout.addLayout(bar)

        self.info = QLabel("Open a subtitle file or load the sample.")
        self.info.setWordWrap(True)
        layout.addWidget(self.info)

        self.table = QTableWidget(0, 4)
        self.table.setHorizontalHeaderLabels(
            ["ID", "Start", "End", "Source / English"]
        )
        self.table.horizontalHeader().setStretchLastSection(True)
        self.table.setEditTriggers(
            QTableWidget.EditTrigger.DoubleClicked
            | QTableWidget.EditTrigger.EditKeyPressed
            | QTableWidget.EditTrigger.SelectedClicked
        )
        self.table.cellChanged.connect(self._on_cell_changed)
        layout.addWidget(self.table, 1)

        self.apply_settings(settings)

    def apply_settings(self, settings: AppSettings) -> None:
        self.settings = settings
        idx = self.provider_box.findData(settings.provider)
        if idx >= 0:
            self.provider_box.setCurrentIndex(idx)
        self.quality_box.setCurrentText(settings.quality)
        idx = self.export_mode.findData(settings.export_mode)
        if idx >= 0:
            self.export_mode.setCurrentIndex(idx)

    def _open(self) -> None:
        path, _ = QFileDialog.getOpenFileName(
            self,
            "Open subtitles",
            "",
            "Subtitles (*.srt *.vtt);;All files (*)",
        )
        if not path:
            return
        try:
            doc = load_subtitle_file(path)
        except Exception as exc:  # noqa: BLE001 — show parse errors in UI
            QMessageBox.critical(self, "Could not open", str(exc))
            return
        self._set_document(doc)

    def _load_sample(self) -> None:
        from ..providers.mock import sample_cues

        self._set_document(
            SubtitleDocument(
                cues=sample_cues(),
                source_path="<sample>",
                source_format="srt",
                source_language_hint="fr",
            )
        )

    def _set_document(self, doc: SubtitleDocument) -> None:
        self.doc = doc
        self.translate_btn.setEnabled(True)
        self.export_btn.setEnabled(len(doc) > 0)
        self.info.setText(
            f"{doc.source_path} — {len(doc)} cues, format={doc.source_format}, "
            f"translated={doc.translated_count()}"
        )
        self._reload_table()

    def _reload_table(self) -> None:
        assert self.doc is not None
        cues = self.doc.cues
        self.table.blockSignals(True)
        self.table.setRowCount(len(cues))
        for row, cue in enumerate(cues):
            id_item = QTableWidgetItem(cue.id)
            id_item.setFlags(id_item.flags() & ~Qt.ItemFlag.ItemIsEditable)
            self.table.setItem(row, 0, id_item)
            start_item = QTableWidgetItem(f"{cue.start:.3f}")
            start_item.setFlags(start_item.flags() & ~Qt.ItemFlag.ItemIsEditable)
            self.table.setItem(row, 1, start_item)
            end_item = QTableWidgetItem(f"{cue.end:.3f}")
            end_item.setFlags(end_item.flags() & ~Qt.ItemFlag.ItemIsEditable)
            self.table.setItem(row, 2, end_item)
            display = (
                cue.source_text
                if not cue.translated_text
                else f"{cue.source_text}\n{cue.translated_text}"
            )
            cell = QTableWidgetItem(display)
            cell.setData(Qt.ItemDataRole.UserRole, row)
            self.table.setItem(row, 3, cell)
        self.table.blockSignals(False)

    def _on_cell_changed(self, row: int, col: int) -> None:
        if col != 3 or self.doc is None:
            return
        item = self.table.item(row, col)
        if item is None or row >= len(self.doc.cues):
            return
        text = item.text()
        cue = self.doc.cues[row]
        if "\n" in text:
            src, _, en = text.partition("\n")
            cue.source_text = src
            cue.translated_text = en
        elif cue.translated_text or text != cue.source_text:
            # English edit (or first draft) without touching source line
            cue.translated_text = text
        assert self.doc is not None
        warn = overrun_message(cue.translated_text, cue)
        base = (
            f"{self.doc.source_path} — {len(self.doc)} cues, "
            f"translated={self.doc.translated_count()}"
        )
        self.info.setText(f"{base} | {warn}" if warn else base)

    def _translate(self) -> None:
        if self.doc is None or not self.doc.cues:
            return
        provider_name = self.provider_box.currentData()
        quality = self.quality_box.currentText()
        provider = get_provider(
            provider_name, api_key=self.settings.gemini_api_key or None
        )
        before_ids = [c.id for c in self.doc.cues]
        before_times = [(c.start, c.end) for c in self.doc.cues]
        req = TranslationRequest(
            cues=list(self.doc.cues),
            target_language=self.settings.target_language or "en",
            quality=quality,
            glossary=None,
        )
        try:
            result = provider.translate(req)
        except ProviderError as exc:
            QMessageBox.warning(self, "Translation failed", str(exc))
            return
        except Exception as exc:  # noqa: BLE001
            QMessageBox.critical(self, "Unexpected error", str(exc))
            return

        if len(result.translated) != len(self.doc.cues):
            QMessageBox.critical(
                self,
                "Rejected result",
                "Provider returned wrong cue count; discarding result.",
            )
            return

        for cue, en in zip(self.doc.cues, result.translated):
            cue.translated_text = en

        # integrity: ids and timings must not change
        if [c.id for c in self.doc.cues] != before_ids or [
            (c.start, c.end) for c in self.doc.cues
        ] != before_times:
            QMessageBox.critical(self, "Integrity", "Cue ids/timestamps changed — rolling back.")
            return

        self._reload_table()
        warnings = [
            msg
            for cue in self.doc.cues
            if (msg := overrun_message(cue.translated_text, cue))
        ]
        summary = (
            f"Translated with {result.provider} ({quality}). "
            f"{self.doc.translated_count()}/{len(self.doc)} cues. {result.notes}"
        )
        if warnings:
            summary += "\n" + "\n".join(warnings[:8])
            if len(warnings) > 8:
                summary += f"\n… and {len(warnings) - 8} more"
        self.info.setText(summary)

    def _export(self) -> None:
        if self.doc is None:
            return
        mode = self.export_mode.currentData()
        default_name = "translated_en.srt"
        if self.doc.source_path and self.doc.source_path != "<sample>":
            base = Path(self.doc.source_path)
            default_name = base.with_name(base.stem + "_en" + base.suffix).name
        path, _ = QFileDialog.getSaveFileName(
            self,
            "Export subtitles",
            default_name,
            "Subtitles (*.srt *.vtt);;All files (*)",
        )
        if not path:
            return
        snapshot = list(self.doc.cues)
        try:
            out = save_subtitle_file(path, self.doc.cues, mode=mode)
        except Exception as exc:  # noqa: BLE001
            QMessageBox.critical(self, "Export failed", str(exc))
            return
        problems = validate_cue_integrity(snapshot, self.doc.cues)
        msg = f"Wrote {out}"
        if problems:
            msg += "\nWarnings:\n" + "\n".join(problems)
        else:
            msg += "\nCue ids, order, and timestamps preserved."
        QMessageBox.information(self, "Export", msg)
