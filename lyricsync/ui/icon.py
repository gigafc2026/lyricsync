"""Application icon drawn at runtime (no binary assets required)."""

from __future__ import annotations

from PyQt6.QtCore import QRectF, Qt
from PyQt6.QtGui import QColor, QIcon, QPainter, QPen, QPixmap


def _pixmap(size: int) -> QPixmap:
    pixmap = QPixmap(size, size)
    pixmap.fill(Qt.GlobalColor.transparent)
    painter = QPainter(pixmap)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)

    radius = size * 0.24
    painter.setPen(Qt.PenStyle.NoPen)
    painter.setBrush(QColor("#6C8CFF"))
    painter.drawRoundedRect(QRectF(0, 0, size, size), radius, radius)

    painter.setPen(QPen(QColor("#F5F8FF"), max(2.0, size * 0.055), Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
    left = size * 0.24
    widths = (0.52, 0.38, 0.46, 0.28)
    for index, width in enumerate(widths):
        y = size * (0.32 + index * 0.13)
        painter.drawLine(int(left), int(y), int(left + size * width), int(y))

    painter.setPen(Qt.PenStyle.NoPen)
    painter.setBrush(QColor("#0B0E14"))
    painter.drawEllipse(QRectF(size * 0.63, size * 0.60, size * 0.16, size * 0.16))
    painter.end()
    return pixmap


def app_icon() -> QIcon:
    icon = QIcon()
    for size in (16, 24, 32, 48, 64, 128, 256):
        icon.addPixmap(_pixmap(size))
    return icon
