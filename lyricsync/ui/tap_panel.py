"""Manual tap-to-sync panel."""

from __future__ import annotations

from PyQt6.QtCore import pyqtSignal
from PyQt6.QtWidgets import QHBoxLayout, QLabel, QPushButton, QWidget

from ..formats import ms_to_clock
from ..models import LyricLine
from .widgets import Card


class TapPanel(Card):
    markRequested = pyqtSignal()
    endRequested = pyqtSignal()
    undoRequested = pyqtSignal()

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__("SINKRONISASI MANUAL", parent)
        self._undo_enabled = False

        self.line_label = QLabel("Belum ada lirik")
        self.line_label.setObjectName("TapLine")
        self.line_label.setWordWrap(True)

        self.next_label = QLabel("Tempel lirik lalu tekan \"Terapkan Lirik\".")
        self.next_label.setObjectName("TapNext")
        self.next_label.setWordWrap(True)

        self.counter_label = QLabel("0 baris tersinkron")
        self.counter_label.setObjectName("TapCounter")

        self.mark_button = QPushButton("Tandai  (Space)")
        self.mark_button.setObjectName("Primary")
        self.mark_button.setToolTip("Tandai awal baris saat ini, tekan lagi untuk menandai akhir")
        self.end_button = QPushButton("Akhiri baris  (↓)")
        self.end_button.setToolTip("Tandai akhir baris dan lanjut ke baris berikutnya")
        self.undo_button = QPushButton("Urungkan")
        self.undo_button.setObjectName("Ghost")
        self.undo_button.setToolTip("Batalkan penandaan terakhir (Ctrl+Z)")
        self.undo_button.setEnabled(False)

        self.mark_button.clicked.connect(self.markRequested)
        self.end_button.clicked.connect(self.endRequested)
        self.undo_button.clicked.connect(self.undoRequested)

        self.body.addWidget(self.line_label)
        self.body.addWidget(self.next_label)
        row = QHBoxLayout()
        row.setSpacing(8)
        row.addWidget(self.mark_button, 1)
        row.addWidget(self.end_button, 1)
        row.addWidget(self.undo_button)
        self.body.addLayout(row)
        self.body.addWidget(self.counter_label)

    def set_undo_enabled(self, enabled: bool) -> None:
        self._undo_enabled = enabled
        self.undo_button.setEnabled(enabled)

    def set_state(self, lines: list[LyricLine], index: int) -> None:
        has_lines = bool(lines)
        self.mark_button.setEnabled(has_lines)
        self.end_button.setEnabled(has_lines)
        if not has_lines:
            self.line_label.setText("Belum ada lirik")
            self.next_label.setText("Tempel lirik di panel kiri lalu tekan \"Terapkan Lirik\".")
            self.counter_label.setText("0 baris tersinkron")
            return

        index = min(max(0, index), len(lines) - 1)
        line = lines[index]
        self.line_label.setText(f"{index + 1:02d}   {line.text}")

        if index + 1 < len(lines):
            self.next_label.setText(f"Berikutnya: {lines[index + 1].text}")
        else:
            self.next_label.setText("Baris terakhir")

        synced = sum(1 for item in lines if item.is_synced)
        if line.start_ms is None:
            state = "menunggu awal baris"
        elif line.end_ms is None:
            state = f"mulai {ms_to_clock(line.start_ms)} — menunggu akhir"
        else:
            state = f"{ms_to_clock(line.start_ms)} → {ms_to_clock(line.end_ms)}"
        self.counter_label.setText(f"{synced}/{len(lines)} baris tersinkron · {state}")
