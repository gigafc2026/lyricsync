"""Colour tokens and the application stylesheet (flat, minimal, modern)."""

from __future__ import annotations

from dataclasses import asdict, dataclass
from string import Template

from PyQt6.QtGui import QColor, QFont


@dataclass(frozen=True)
class Theme:
    name: str
    bg: str
    surface: str
    surface_alt: str
    surface_hover: str
    border: str
    border_strong: str
    text: str
    muted: str
    accent: str
    accent_hover: str
    accent_soft: str
    accent_text: str
    danger: str

    def color(self, field: str) -> QColor:
        return QColor(getattr(self, field))


DARK = Theme(
    name="dark",
    bg="#0B0E14",
    surface="#12161F",
    surface_alt="#1A2130",
    surface_hover="#202939",
    border="#242D3C",
    border_strong="#334054",
    text="#E8EEF7",
    muted="#8C9AAD",
    accent="#6C8CFF",
    accent_hover="#7E9BFF",
    accent_soft="#22304F",
    accent_text="#0A1020",
    danger="#FF6B6B",
)

LIGHT = Theme(
    name="light",
    bg="#F4F6FA",
    surface="#FFFFFF",
    surface_alt="#F1F4F9",
    surface_hover="#E9EEF6",
    border="#DFE5EE",
    border_strong="#C9D3E0",
    text="#111827",
    muted="#67758A",
    accent="#3B5BDB",
    accent_hover="#4C6BE8",
    accent_soft="#E3E9FD",
    accent_text="#FFFFFF",
    danger="#D64545",
)


def dark_theme() -> Theme:
    return DARK


def light_theme() -> Theme:
    return LIGHT


def ui_font(size: int = 10, weight: QFont.Weight = QFont.Weight.Normal, italic: bool = False) -> QFont:
    font = QFont("Segoe UI", size)
    font.setWeight(weight)
    font.setItalic(italic)
    font.setStyleStrategy(QFont.StyleStrategy.PreferAntialias)
    return font


_STYLESHEET = Template(
    """
QWidget {
    color: $text;
    font-family: "Segoe UI", "Inter", "Helvetica Neue", Arial, sans-serif;
    font-size: 13px;
}
QMainWindow, QWidget#Root, QDialog {
    background-color: $bg;
}
QFrame#Card {
    background-color: $surface;
    border: 1px solid $border;
    border-radius: 16px;
}
QLabel#CardTitle {
    color: $muted;
    font-size: 11px;
    font-weight: 700;
}
QLabel#AppTitle {
    font-size: 19px;
    font-weight: 700;
    color: $text;
}
QLabel#AppSubtitle, QLabel#Hint, QLabel#TapNext {
    color: $muted;
    font-size: 12px;
}
QLabel#Clock {
    color: $muted;
    font-family: "Consolas", "Cascadia Mono", monospace;
    font-size: 12px;
}
QLabel#TapLine {
    font-size: 17px;
    font-weight: 600;
    color: $text;
}
QLabel#TapCounter {
    font-size: 11px;
    color: $muted;
}
QLabel#Badge {
    color: $accent;
    background-color: $accent_soft;
    border-radius: 8px;
    padding: 3px 8px;
    font-size: 11px;
    font-weight: 600;
}

QPushButton {
    background-color: $surface_alt;
    border: 1px solid $border;
    border-radius: 9px;
    padding: 7px 14px;
    color: $text;
    font-weight: 500;
}
QPushButton:hover {
    background-color: $surface_hover;
    border-color: $border_strong;
}
QPushButton:pressed {
    background-color: $border;
}
QPushButton:disabled {
    color: $muted;
    background-color: $surface;
    border-color: $border;
}
QPushButton#Primary {
    background-color: $accent;
    border-color: $accent;
    color: $accent_text;
    font-weight: 600;
}
QPushButton#Primary:hover {
    background-color: $accent_hover;
    border-color: $accent_hover;
}
QPushButton#Primary:disabled {
    background-color: $surface_alt;
    border-color: $border;
    color: $muted;
}
QPushButton#Ghost {
    background-color: transparent;
    border-color: transparent;
    color: $muted;
    padding: 6px 10px;
}
QPushButton#Ghost:hover {
    color: $text;
    background-color: $surface_alt;
}
QPushButton#Transport {
    background-color: transparent;
    border: 1px solid $border;
    border-radius: 12px;
    padding: 0;
    font-size: 15px;
}
QPushButton#Transport:hover {
    border-color: $accent;
    color: $accent;
}
QPushButton#TransportPlay {
    background-color: $accent;
    border: 1px solid $accent;
    border-radius: 18px;
    color: $accent_text;
    font-size: 15px;
    font-weight: 700;
}
QPushButton#TransportPlay:hover {
    background-color: $accent_hover;
    border-color: $accent_hover;
}

QLineEdit, QComboBox, QSpinBox, QDoubleSpinBox {
    background-color: $surface_alt;
    border: 1px solid $border;
    border-radius: 9px;
    padding: 6px 10px;
    color: $text;
    selection-background-color: $accent_soft;
}
QLineEdit:focus, QComboBox:focus, QSpinBox:focus {
    border-color: $accent;
}
QComboBox::drop-down {
    border: none;
    width: 20px;
}
QComboBox QAbstractItemView {
    background-color: $surface;
    border: 1px solid $border;
    border-radius: 8px;
    padding: 4px;
    selection-background-color: $accent_soft;
    outline: none;
}

QPlainTextEdit, QTextEdit {
    background-color: $surface_alt;
    border: 1px solid $border;
    border-radius: 12px;
    padding: 10px;
    color: $text;
    selection-background-color: $accent_soft;
    font-size: 14px;
}
QPlainTextEdit:focus, QTextEdit:focus {
    border-color: $border_strong;
}

QTabWidget::pane {
    border: 1px solid $border;
    border-radius: 12px;
    top: -1px;
    background-color: $surface_alt;
}
QTabBar::tab {
    background: transparent;
    color: $muted;
    padding: 8px 16px;
    margin-right: 4px;
    border: none;
    border-bottom: 2px solid transparent;
}
QTabBar::tab:hover {
    color: $text;
}
QTabBar::tab:selected {
    color: $text;
    border-bottom: 2px solid $accent;
}

QTableWidget {
    background-color: transparent;
    border: none;
    gridline-color: $border;
    selection-background-color: $accent_soft;
    selection-color: $text;
    alternate-background-color: $surface_alt;
}
QTableWidget::item {
    padding: 5px 6px;
    border-bottom: 1px solid $border;
}
QTableWidget::item:selected {
    background-color: $accent_soft;
    color: $text;
}
QHeaderView::section {
    background-color: transparent;
    color: $muted;
    border: none;
    border-bottom: 1px solid $border;
    padding: 7px 6px;
    font-size: 11px;
    font-weight: 600;
}
QTableCornerButton::section {
    background: transparent;
    border: none;
}

QSlider::groove:horizontal {
    height: 4px;
    background-color: $border;
    border-radius: 2px;
}
QSlider::sub-page:horizontal {
    background-color: $accent;
    border-radius: 2px;
}
QSlider::handle:horizontal {
    background-color: $text;
    width: 13px;
    margin: -5px 0;
    border-radius: 6px;
}
QSlider::handle:horizontal:hover {
    background-color: $accent;
}

QMenu {
    background-color: $surface;
    border: 1px solid $border;
    border-radius: 10px;
    padding: 6px;
}
QMenu::item {
    padding: 7px 28px 7px 14px;
    border-radius: 7px;
    color: $text;
}
QMenu::item:selected {
    background-color: $accent_soft;
}
QMenu::separator {
    height: 1px;
    background-color: $border;
    margin: 5px 8px;
}

QProgressBar {
    background-color: $surface_alt;
    border: 1px solid $border;
    border-radius: 6px;
    min-height: 8px;
    max-height: 8px;
    text-align: center;
}
QProgressBar::chunk {
    background-color: $accent;
    border-radius: 5px;
}

QCheckBox {
    color: $text;
    spacing: 8px;
}
QCheckBox::indicator {
    width: 16px;
    height: 16px;
    border-radius: 5px;
    border: 1px solid $border_strong;
    background-color: $surface_alt;
}
QCheckBox::indicator:checked {
    background-color: $accent;
    border-color: $accent;
}

QScrollBar:vertical {
    background: transparent;
    width: 10px;
    margin: 4px 2px 4px 2px;
}
QScrollBar::handle:vertical {
    background-color: $border_strong;
    border-radius: 5px;
    min-height: 30px;
}
QScrollBar::handle:vertical:hover {
    background-color: $muted;
}
QScrollBar:horizontal {
    background: transparent;
    height: 10px;
    margin: 2px 4px;
}
QScrollBar::handle:horizontal {
    background-color: $border_strong;
    border-radius: 5px;
    min-width: 30px;
}
QScrollBar::add-line, QScrollBar::sub-line {
    width: 0;
    height: 0;
}
QScrollBar::add-page, QScrollBar::sub-page {
    background: transparent;
}

QSplitter::handle {
    background-color: transparent;
}
QStatusBar {
    background-color: $surface;
    border-top: 1px solid $border;
    color: $muted;
    font-size: 12px;
}
QStatusBar QLabel {
    color: $muted;
    font-size: 12px;
}
QToolTip {
    background-color: $surface;
    color: $text;
    border: 1px solid $border;
    border-radius: 6px;
    padding: 5px 8px;
}
"""
)


def build_stylesheet(theme: Theme) -> str:
    return _STYLESHEET.substitute(asdict(theme))
