"""Playback transport: play/pause, stop, seek bar, time and speed."""

from __future__ import annotations

from PyQt6.QtCore import Qt, pyqtSignal
from PyQt6.QtGui import QKeySequence, QShortcut
from PyQt6.QtWidgets import (
    QApplication,
    QComboBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPlainTextEdit,
    QPushButton,
    QSlider,
    QTextEdit,
    QWidget,
)

from ..formats import ms_to_clock

_RATES = [0.5, 0.75, 1.0, 1.25, 1.5]


class PlayerControls(QWidget):
    playPauseRequested = pyqtSignal()
    stopRequested = pyqtSignal()
    seekRequested = pyqtSignal(int)
    rateChanged = pyqtSignal(float)

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._duration_ms = 0
        self._seeking = False

        self.stop_button = QPushButton("■")
        self.stop_button.setObjectName("Transport")
        self.stop_button.setFixedSize(40, 40)
        self.stop_button.setToolTip("Stop (kembali ke awal)")

        self.play_button = QPushButton("▶")
        self.play_button.setObjectName("TransportPlay")
        self.play_button.setFixedSize(56, 56)
        self.play_button.setToolTip("Putar / jeda (Ctrl+Space)")

        self.seek_slider = QSlider(Qt.Orientation.Horizontal)
        self.seek_slider.setRange(0, 1000)
        self.seek_slider.setToolTip("Posisi audio")

        self.time_label = QLabel("00:00.000 / 00:00.000")
        self.time_label.setObjectName("Clock")

        self.rate_label = QLabel("Kecepatan")
        self.rate_label.setObjectName("Hint")
        self.rate_label.setToolTip("Kecepatan pemutaran (0.5×–1.5×)")

        self.rate_combo = QComboBox()
        for rate in _RATES:
            self.rate_combo.addItem(f"{rate:g}x", rate)
        self.rate_combo.setCurrentIndex(_RATES.index(1.0))
        self.rate_combo.setFixedWidth(84)
        self.rate_combo.setToolTip(
            "Kecepatan pemutaran — perlambat untuk menandai lirik dengan lebih teliti ([ / ])"
        )

        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(10)
        layout.addWidget(self.stop_button)
        layout.addWidget(self.play_button)
        layout.addWidget(self.seek_slider, 1)
        layout.addWidget(self.time_label)
        layout.addSpacing(4)
        layout.addWidget(self.rate_label)
        layout.addWidget(self.rate_combo)

        self._shortcuts = []
        for sequence, step in (("[", -1), ("]", 1)):
            shortcut = QShortcut(QKeySequence(sequence), self)
            shortcut.activated.connect(lambda s=step: self.step_rate(s))
            self._shortcuts.append(shortcut)

        self.play_button.clicked.connect(self.playPauseRequested)
        self.stop_button.clicked.connect(self.stopRequested)
        self.seek_slider.sliderPressed.connect(self._on_pressed)
        self.seek_slider.sliderReleased.connect(self._on_released)
        self.seek_slider.sliderMoved.connect(self._on_slider_moved)
        self.rate_combo.currentIndexChanged.connect(self._on_rate_changed)

    # ------------------------------------------------------------------ #
    # State updates
    # ------------------------------------------------------------------ #
    def set_duration(self, duration_ms: int) -> None:
        self._duration_ms = max(0, int(duration_ms))
        self.seek_slider.setRange(0, max(1, self._duration_ms))
        if not self._seeking:
            self.seek_slider.setValue(0)
        self._update_time_label(0)

    def set_position(self, position_ms: int) -> None:
        if not self._seeking:
            self.seek_slider.blockSignals(True)
            self.seek_slider.setValue(min(max(0, int(position_ms)), self.seek_slider.maximum()))
            self.seek_slider.blockSignals(False)
        self._update_time_label(position_ms)

    def set_playing(self, playing: bool) -> None:
        self.play_button.setText("❚❚" if playing else "▶")

    # ------------------------------------------------------------------ #
    # Internals
    # ------------------------------------------------------------------ #
    def _update_time_label(self, position_ms: int) -> None:
        self.time_label.setText(f"{ms_to_clock(position_ms)} / {ms_to_clock(self._duration_ms)}")

    def _on_pressed(self) -> None:
        self._seeking = True

    def _on_released(self) -> None:
        self._seeking = False
        if self._duration_ms > 0:
            self.seekRequested.emit(self.seek_slider.value())

    def _on_slider_moved(self, value: int) -> None:
        self._update_time_label(value)

    def _on_rate_changed(self, index: int) -> None:
        rate = self.rate_combo.itemData(index)
        if rate:
            self.rateChanged.emit(float(rate))

    def step_rate(self, direction: int) -> None:
        """Move the speed selector one step slower (``-1``) or faster (``+1``)."""

        focus = QApplication.focusWidget()
        if isinstance(focus, (QLineEdit, QPlainTextEdit, QTextEdit)):
            return
        index = self.rate_combo.currentIndex() + int(direction)
        index = max(0, min(self.rate_combo.count() - 1, index))
        if index != self.rate_combo.currentIndex():
            self.rate_combo.setCurrentIndex(index)
