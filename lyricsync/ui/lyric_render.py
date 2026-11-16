"""Karaoke lyric renderer shared by the live preview and video export."""

from __future__ import annotations

from dataclasses import dataclass

from PyQt6.QtCore import QPointF, QRectF, Qt
from PyQt6.QtGui import QColor, QFont, QFontMetricsF, QPainter

from ..formats import distribute_words
from ..models import LyricLine
from .theme import Theme, ui_font


@dataclass
class RenderStyle:
    text_color: QColor
    active_color: QColor
    dim_color: QColor
    font_family: str = "Segoe UI"
    font_px: int = 0
    max_width_ratio: float = 0.9


def style_for_theme(theme: Theme, font_px: int = 0) -> RenderStyle:
    return RenderStyle(
        text_color=theme.color("text"),
        active_color=theme.color("accent"),
        dim_color=theme.color("muted"),
        font_px=font_px,
    )


def _line_end(lines: list[LyricLine], index: int) -> int:
    line = lines[index]
    if line.end_ms is not None:
        return int(line.end_ms)
    if index + 1 < len(lines) and lines[index + 1].start_ms is not None:
        return int(lines[index + 1].start_ms)
    return int(line.start_ms or 0) + 4000


def active_line_index(lines: list[LyricLine], position_ms: int) -> int:
    """Index of the line being sung at ``position_ms`` (``-1`` before start)."""

    active = -1
    for index, line in enumerate(lines):
        if line.start_ms is None or not (line.text or "").strip():
            continue
        start = int(line.start_ms)
        if start <= position_ms:
            active = index
        elif active >= 0:
            break
    if active >= 0 and position_ms > _line_end(lines, active) and active + 1 < len(lines):
        next_line = lines[active + 1]
        if next_line.start_ms is None or position_ms < int(next_line.start_ms):
            return active
    return active


def _draw_word(
    painter: QPainter,
    x: float,
    baseline: float,
    width: float,
    text: str,
    progress: float,
    base_color: QColor,
    active_color: QColor,
    fm: QFontMetricsF,
) -> None:
    painter.setPen(base_color)
    painter.drawText(QPointF(x, baseline), text)
    if progress <= 0:
        return
    if progress >= 1:
        painter.setPen(active_color)
        painter.drawText(QPointF(x, baseline), text)
        return
    painter.save()
    painter.setClipRect(QRectF(x, baseline - fm.ascent() - 2, width * progress, fm.height() + 4))
    painter.setPen(active_color)
    painter.drawText(QPointF(x, baseline), text)
    painter.restore()


def _draw_karaoke_line(
    painter: QPainter,
    center_x: float,
    center_y: float,
    line: LyricLine,
    position_ms: int,
    font: QFont,
    style: RenderStyle,
    max_width: float,
) -> None:
    words = line.words or distribute_words(line)
    words = [word for word in words if (word.text or "").strip()]
    if not words:
        return

    fm = QFontMetricsF(font)
    painter.setFont(font)
    space = fm.horizontalAdvance(" ")

    rows: list[tuple[list, float]] = []
    current: list = []
    current_width = 0.0
    for word in words:
        word_width = fm.horizontalAdvance(word.text)
        extra = word_width if not current else word_width + space
        if current and current_width + extra > max_width:
            rows.append((current, current_width))
            current = [word]
            current_width = word_width
        else:
            current.append(word)
            current_width += extra
    if current:
        rows.append((current, current_width))

    line_height = fm.height() * 1.2
    total_height = line_height * len(rows)
    baseline = center_y - total_height / 2 + fm.ascent() + (line_height - fm.height()) / 2
    base_color = QColor(style.text_color)
    base_color.setAlphaF(0.82)

    for row_index, (row_words, row_width) in enumerate(rows):
        x = center_x - row_width / 2
        y = baseline + row_index * line_height
        for word in row_words:
            word_width = fm.horizontalAdvance(word.text)
            duration = max(1, int(word.end_ms) - int(word.start_ms))
            progress = (position_ms - int(word.start_ms)) / duration
            progress = min(1.0, max(0.0, progress))
            _draw_word(
                painter,
                x,
                y,
                word_width,
                word.text,
                progress,
                base_color,
                style.active_color,
                fm,
            )
            x += word_width + space


def paint_lyrics(
    painter: QPainter,
    rect: QRectF,
    lines: list[LyricLine],
    position_ms: int,
    style: RenderStyle,
) -> int:
    """Paint the scrolling karaoke view. Returns the active line index."""

    painter.save()
    painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
    painter.setRenderHint(QPainter.RenderHint.TextAntialiasing, True)

    visible = [line for line in lines if (line.text or "").strip()]
    if not visible:
        painter.setFont(ui_font(11))
        painter.setPen(style.dim_color)
        painter.drawText(rect, int(Qt.AlignmentFlag.AlignCenter), "Pratinjau lirik akan tampil di sini")
        painter.restore()
        return -1

    base_px = style.font_px or max(18, min(58, int(rect.height() * 0.09)))
    active = active_line_index(visible, position_ms)

    if active < 0:
        index_float = 0.0
    elif active == 0:
        index_float = 0.0
    else:
        start = int(visible[active].start_ms or 0)
        fraction = min(1.0, max(0.0, (position_ms - start) / 320.0))
        ease = 1.0 - (1.0 - fraction) ** 3
        index_float = (active - 1) + ease

    gap = base_px * 2.05
    center_x = rect.center().x()
    center_y = rect.center().y()
    max_width = rect.width() * style.max_width_ratio

    start_index = max(0, int(index_float) - 2)
    end_index = min(len(visible), int(index_float) + 4)
    for index in range(start_index, end_index):
        line = visible[index]
        distance = index - index_float
        is_active = index == active
        scale = 1.0 if is_active else max(0.56, 0.74 - (abs(distance) - 1) * 0.07)
        font = QFont(style.font_family)
        font.setPixelSize(max(11, int(base_px * scale)))
        font.setWeight(QFont.Weight.DemiBold if is_active else QFont.Weight.Medium)
        font.setStyleStrategy(QFont.StyleStrategy.PreferAntialias)
        y_center = center_y + distance * gap
        if y_center < rect.top() - gap * 1.2 or y_center > rect.bottom() + gap * 1.2:
            continue

        if is_active:
            _draw_karaoke_line(
                painter,
                center_x,
                y_center,
                line,
                position_ms,
                font,
                style,
                max_width,
            )
        else:
            painter.setFont(font)
            color = QColor(style.dim_color)
            color.setAlphaF(max(0.2, 0.6 - (abs(distance) - 1) * 0.16))
            painter.setPen(color)
            fm = QFontMetricsF(font)
            text = fm.elidedText(line.text.strip(), Qt.TextElideMode.ElideRight, max_width)
            width = fm.horizontalAdvance(text)
            baseline = y_center + (fm.ascent() - fm.descent()) / 2
            painter.drawText(QPointF(center_x - width / 2, baseline), text)

    painter.restore()
    return active
