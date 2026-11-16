"""Interactive waveform with a seek playhead."""

from __future__ import annotations

from PyQt6.QtCore import QRectF, Qt, pyqtSignal
from PyQt6.QtGui import QPainter, QPen
from PyQt6.QtWidgets import QSizePolicy, QWidget

from .theme import Theme, dark_theme, ui_font


class WaveformWidget(QWidget):
    """Draws cached peaks and emits seek requests on click/drag."""

    seekRequested = pyqtSignal(int)

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._peaks: list[float] = []
        self._duration_ms = 0
        self._position_ms = 0
        self._theme: Theme = dark_theme()
        self._dragging = False
        self.setMinimumHeight(120)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setMouseTracking(True)
        self.setToolTip("Klik atau geser untuk berpindah posisi audio")

    # ------------------------------------------------------------------ #
    # State
    # ------------------------------------------------------------------ #
    def set_theme(self, theme: Theme) -> None:
        self._theme = theme
        self.update()

    def set_peaks(self, peaks: list[float], duration_ms: int) -> None:
        self._peaks = list(peaks or [])
        if duration_ms > 0:
            self._duration_ms = int(duration_ms)
        self.update()

    def set_duration(self, duration_ms: int) -> None:
        self._duration_ms = max(0, int(duration_ms))
        self.update()

    def set_position(self, position_ms: int) -> None:
        self._position_ms = max(0, int(position_ms))
        self.update()

    def clear(self) -> None:
        self._peaks = []
        self._duration_ms = 0
        self._position_ms = 0
        self.update()

    # ------------------------------------------------------------------ #
    # Interaction
    # ------------------------------------------------------------------ #
    def _position_to_ms(self, x: float) -> int:
        width = max(1, self.width())
        ratio = min(1.0, max(0.0, x / width))
        return int(ratio * self._duration_ms)

    def mousePressEvent(self, event) -> None:  # noqa: N802 - Qt API
        if self._duration_ms <= 0:
            return
        self._dragging = True
        self.seekRequested.emit(self._position_to_ms(event.position().x()))

    def mouseMoveEvent(self, event) -> None:  # noqa: N802 - Qt API
        if self._dragging and self._duration_ms > 0:
            self.seekRequested.emit(self._position_to_ms(event.position().x()))

    def mouseReleaseEvent(self, event) -> None:  # noqa: N802 - Qt API
        self._dragging = False

    # ------------------------------------------------------------------ #
    # Painting
    # ------------------------------------------------------------------ #
    def paintEvent(self, event) -> None:  # noqa: N802 - Qt API
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        rect = QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(self._theme.color("surface_alt"))
        painter.drawRoundedRect(rect, 12, 12)

        if not self._peaks or self._duration_ms <= 0:
            painter.setPen(self._theme.color("muted"))
            painter.setFont(ui_font(10))
            painter.drawText(
                rect,
                int(Qt.AlignmentFlag.AlignCenter),
                "Belum ada audio\nTarik file audio ke jendela ini atau klik \"Buka Audio\"",
            )
            painter.end()
            return

        inner = rect.adjusted(14, 12, -14, -20)
        center_y = inner.center().y()
        half_height = inner.height() / 2
        columns = max(1, int(inner.width() / 3))
        bar_width = max(1.5, inner.width() / columns - 1.2)
        spacing = inner.width() / columns
        peaks = self._peaks
        peak_count = len(peaks)
        progress = min(1.0, max(0.0, self._position_ms / max(1, self._duration_ms)))

        played_color = self._theme.color("accent")
        pending_color = self._theme.color("border_strong")

        for index in range(columns):
            ratio = (index + 0.5) / columns
            bucket = peaks[min(peak_count - 1, int(ratio * peak_count))]
            height = max(2.0, bucket * half_height * 0.95)
            x = inner.left() + index * spacing
            color = played_color if ratio <= progress else pending_color
            painter.setBrush(color)
            painter.drawRoundedRect(
                QRectF(x, center_y - height, bar_width, height * 2),
                bar_width / 2,
                bar_width / 2,
            )

        playhead_x = inner.left() + progress * inner.width()
        painter.setPen(QPen(self._theme.color("text"), 1.4))
        painter.drawLine(int(playhead_x), int(inner.top()), int(playhead_x), int(inner.bottom()))
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(self._theme.color("text"))
        painter.drawEllipse(QRectF(playhead_x - 3.5, inner.top() - 1, 7, 7))

        painter.setFont(ui_font(9))
        painter.setPen(self._theme.color("muted"))
        total_seconds = self._duration_ms // 1000
        current_seconds = self._position_ms // 1000
        painter.drawText(int(inner.left()), int(rect.bottom() - 5), f"{current_seconds // 60:02d}:{current_seconds % 60:02d}")
        total_text = f"{total_seconds // 60:02d}:{total_seconds % 60:02d}"
        painter.drawText(
            int(inner.right() - painter.fontMetrics().horizontalAdvance(total_text)),
            int(rect.bottom() - 5),
            total_text,
        )
        painter.end()
