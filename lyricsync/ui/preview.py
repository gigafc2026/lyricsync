"""Live scrolling lyric preview widget."""

from __future__ import annotations

from PyQt6.QtCore import QRectF, Qt
from PyQt6.QtGui import QPainter
from PyQt6.QtWidgets import QSizePolicy, QWidget

from ..models import LyricLine
from .lyric_render import paint_lyrics, style_for_theme
from .theme import Theme, dark_theme


class KaraokePreview(QWidget):
    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._lines: list[LyricLine] = []
        self._position_ms = 0
        self._theme: Theme = dark_theme()
        self.setMinimumHeight(240)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)

    def set_theme(self, theme: Theme) -> None:
        self._theme = theme
        self.update()

    def set_lines(self, lines: list[LyricLine]) -> None:
        self._lines = lines
        self.update()

    def set_position(self, position_ms: int) -> None:
        if position_ms == self._position_ms:
            return
        self._position_ms = max(0, int(position_ms))
        self.update()

    def paintEvent(self, event) -> None:  # noqa: N802 - Qt API
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        rect = QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(self._theme.color("surface_alt"))
        painter.drawRoundedRect(rect, 14, 14)
        inner = rect.adjusted(20, 16, -20, -16)
        paint_lyrics(painter, inner, self._lines, self._position_ms, style_for_theme(self._theme))
        painter.end()
