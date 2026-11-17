"""Timestamp table with millisecond editing and nudging."""

from __future__ import annotations

from PyQt6.QtCore import Qt, pyqtSignal
from PyQt6.QtWidgets import (
    QAbstractItemView,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QPushButton,
    QStyledItemDelegate,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from ..formats import ms_to_clock, parse_time
from ..models import LyricLine
from .theme import Theme, dark_theme

_DASH = "—"


class TimeDelegate(QStyledItemDelegate):
    """Simple text editor; invalid values are rejected on commit."""

    def createEditor(self, parent, option, index):  # noqa: N802 - Qt API
        editor = QLineEdit(parent)
        editor.setAlignment(Qt.AlignmentFlag.AlignCenter)
        editor.setPlaceholderText("mm:ss.mmm")
        return editor

    def setEditorData(self, editor, index):  # noqa: N802 - Qt API
        editor.setText(str(index.data(Qt.ItemDataRole.DisplayRole) or ""))
        editor.selectAll()

    def setModelData(self, editor, model, index):  # noqa: N802 - Qt API
        value = parse_time(editor.text())
        if value is None:
            return
        model.setData(index, ms_to_clock(value), Qt.ItemDataRole.EditRole)


class TimestampTable(QWidget):
    timesChanged = pyqtSignal()
    playRowRequested = pyqtSignal(int)

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._lines: list[LyricLine] = []
        self._updating = False
        self._playhead_ms = 0
        self._muted = dark_theme().color("muted")

        toolbar = QHBoxLayout()
        toolbar.setContentsMargins(0, 0, 0, 0)
        toolbar.setSpacing(6)
        caption = QLabel("Geser waktu (baris terpilih, atau semua):")
        caption.setObjectName("Hint")
        toolbar.addWidget(caption)
        toolbar.addStretch(1)
        for label, delta, tip in (
            ("−0.5s", -500, "Mundurkan 500 ms"),
            ("−0.1s", -100, "Mundurkan 100 ms"),
            ("+0.1s", 100, "Majukan 100 ms"),
            ("+0.5s", 500, "Majukan 500 ms"),
        ):
            button = QPushButton(label)
            button.setToolTip(tip)
            button.setFixedHeight(28)
            button.clicked.connect(lambda _checked=False, d=delta: self.nudge(d))
            toolbar.addWidget(button)

        duration_bar = QHBoxLayout()
        duration_bar.setContentsMargins(0, 0, 0, 0)
        duration_bar.setSpacing(6)
        duration_caption = QLabel("Durasi lirik (ubah waktu selesai):")
        duration_caption.setObjectName("Hint")
        duration_bar.addWidget(duration_caption)
        duration_bar.addStretch(1)
        for label, delta, tip in (
            ("−0.5s", -500, "Perpendek durasi 500 ms"),
            ("−0.1s", -100, "Perpendek durasi 100 ms"),
            ("+0.1s", 100, "Perpanjang durasi 100 ms"),
            ("+0.5s", 500, "Perpanjang durasi 500 ms"),
        ):
            button = QPushButton(label)
            button.setToolTip(tip)
            button.setFixedHeight(28)
            button.clicked.connect(lambda _checked=False, d=delta: self.adjust_duration(d))
            duration_bar.addWidget(button)

        playhead_button = QPushButton("Set ke playhead")
        playhead_button.setToolTip("Pakai posisi audio saat ini sebagai waktu mulai")
        playhead_button.setFixedHeight(28)
        playhead_button.clicked.connect(self.set_to_playhead)
        toolbar.addWidget(playhead_button)

        clear_button = QPushButton("Hapus waktu")
        clear_button.setToolTip("Kosongkan timestamp baris terpilih")
        clear_button.setFixedHeight(28)
        clear_button.clicked.connect(self.clear_times)
        toolbar.addWidget(clear_button)

        self.table = QTableWidget(0, 5)
        self.table.setHorizontalHeaderLabels(["#", "Mulai", "Selesai", "Durasi", "Teks"])
        self.table.verticalHeader().setVisible(False)
        self.table.setShowGrid(False)
        self.table.setAlternatingRowColors(False)
        self.table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.table.setSelectionMode(QAbstractItemView.SelectionMode.ExtendedSelection)
        self.table.setEditTriggers(
            QAbstractItemView.EditTrigger.DoubleClicked
            | QAbstractItemView.EditTrigger.SelectedClicked
            | QAbstractItemView.EditTrigger.EditKeyPressed
        )
        self.table.verticalHeader().setDefaultSectionSize(32)
        header = self.table.horizontalHeader()
        header.setSectionResizeMode(0, QHeaderView.ResizeMode.Fixed)
        header.setSectionResizeMode(1, QHeaderView.ResizeMode.Fixed)
        header.setSectionResizeMode(2, QHeaderView.ResizeMode.Fixed)
        header.setSectionResizeMode(3, QHeaderView.ResizeMode.Fixed)
        header.setSectionResizeMode(4, QHeaderView.ResizeMode.Stretch)
        self.table.setColumnWidth(0, 42)
        self.table.setColumnWidth(1, 108)
        self.table.setColumnWidth(2, 108)
        self.table.setColumnWidth(3, 82)
        self.table.setItemDelegateForColumn(1, TimeDelegate(self.table))
        self.table.setItemDelegateForColumn(2, TimeDelegate(self.table))
        self.table.cellChanged.connect(self._on_cell_changed)
        self.table.cellClicked.connect(self._on_cell_clicked)
        self.table.horizontalHeaderItem(0).setToolTip(
            "Klik nomor baris untuk memutar audio mulai dari waktu timestamp baris itu"
        )

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(8)
        layout.addLayout(toolbar)
        layout.addLayout(duration_bar)
        layout.addWidget(self.table, 1)

    # ------------------------------------------------------------------ #
    # Data
    # ------------------------------------------------------------------ #
    def set_theme(self, theme: Theme) -> None:
        self._muted = theme.color("muted")
        if self._lines:
            self._rebuild()

    def set_lines(self, lines: list[LyricLine]) -> None:
        self._lines = lines
        self._rebuild()

    def set_playhead(self, position_ms: int) -> None:
        self._playhead_ms = max(0, int(position_ms))

    def select_row(self, row: int) -> None:
        if 0 <= row < self.table.rowCount():
            self.table.selectRow(row)
            self.table.scrollToItem(self.table.item(row, 1), QAbstractItemView.ScrollHint.PositionAtCenter)

    def selected_rows(self) -> list[int]:
        return sorted({index.row() for index in self.table.selectedIndexes()})

    def _rebuild(self) -> None:
        self._updating = True
        self.table.clearContents()
        self.table.setRowCount(len(self._lines))
        for row, line in enumerate(self._lines):
            number = QTableWidgetItem(str(row + 1))
            number.setFlags(Qt.ItemFlag.ItemIsEnabled | Qt.ItemFlag.ItemIsSelectable)
            number.setForeground(self._muted)
            number.setTextAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
            number.setToolTip("Klik untuk memutar audio dari waktu mulai baris ini")
            self.table.setItem(row, 0, number)

            for column, value in ((1, line.start_ms), (2, line.end_ms)):
                item = QTableWidgetItem(_DASH if value is None else ms_to_clock(int(value)))
                item.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
                self.table.setItem(row, column, item)

            duration = QTableWidgetItem("" if not line.is_synced else f"{line.duration_ms / 1000:.2f} s")
            duration.setFlags(Qt.ItemFlag.ItemIsEnabled | Qt.ItemFlag.ItemIsSelectable)
            duration.setForeground(self._muted)
            duration.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
            self.table.setItem(row, 3, duration)

            text = QTableWidgetItem(line.text)
            text.setFlags(Qt.ItemFlag.ItemIsEnabled | Qt.ItemFlag.ItemIsSelectable)
            self.table.setItem(row, 4, text)
        self._updating = False

    def _refresh_row(self, row: int) -> None:
        if not (0 <= row < len(self._lines)):
            return
        line = self._lines[row]
        self._updating = True
        for column, value in ((1, line.start_ms), (2, line.end_ms)):
            item = self.table.item(row, column)
            if item is not None:
                item.setText(_DASH if value is None else ms_to_clock(int(value)))
        duration = self.table.item(row, 3)
        if duration is not None:
            duration.setText("" if not line.is_synced else f"{line.duration_ms / 1000:.2f} s")
        self._updating = False

    # ------------------------------------------------------------------ #
    # Editing
    # ------------------------------------------------------------------ #
    def _on_cell_clicked(self, row: int, column: int) -> None:
        """Clicking the row number starts playback at that line's timestamp."""

        if column == 0 and 0 <= row < len(self._lines):
            self.playRowRequested.emit(row)

    def _on_cell_changed(self, row: int, column: int) -> None:
        if self._updating or not (0 <= row < len(self._lines)):
            return
        if column not in (1, 2):
            return
        line = self._lines[row]
        item = self.table.item(row, column)
        value = parse_time(item.text()) if item is not None else None
        if value is None:
            self._refresh_row(row)
            return
        if column == 1:
            previous = line.start_ms
            line.start_ms = value
            if previous is not None and line.words:
                delta = value - int(previous)
                for word in line.words:
                    word.start_ms = max(0, word.start_ms + delta)
                    word.end_ms = max(word.start_ms + 40, word.end_ms + delta)
        else:
            line.end_ms = value
            if line.words:
                for word in line.words:
                    word.end_ms = min(word.end_ms, value)
                    word.start_ms = min(word.start_ms, max(0, value - 40))
        self._refresh_row(row)
        self.timesChanged.emit()

    def nudge(self, delta_ms: int) -> None:
        rows = self.selected_rows() or list(range(len(self._lines)))
        changed = False
        for row in rows:
            line = self._lines[row]
            if line.start_ms is not None:
                line.start_ms = max(0, int(line.start_ms) + delta_ms)
                changed = True
            if line.end_ms is not None:
                floor = (int(line.start_ms) + 100) if line.start_ms is not None else 0
                line.end_ms = max(floor, int(line.end_ms) + delta_ms)
            for word in line.words:
                word.start_ms = max(0, word.start_ms + delta_ms)
                word.end_ms = max(word.start_ms + 40, word.end_ms + delta_ms)
            self._refresh_row(row)
        self.table.viewport().update()
        if changed:
            self.timesChanged.emit()

    def adjust_duration(self, delta_ms: int) -> None:
        """Change line length only: start times stay, end times follow the delta."""

        rows = self.selected_rows() or list(range(len(self._lines)))
        changed = False
        for row in rows:
            line = self._lines[row]
            if line.start_ms is None:
                continue
            start = int(line.start_ms)
            current_end = int(line.end_ms) if line.end_ms is not None else start + 2000
            new_end = max(start + 100, current_end + int(delta_ms))
            if line.end_ms is not None and new_end == line.end_ms:
                continue
            line.end_ms = new_end
            if line.words:
                if new_end > int(line.words[-1].end_ms):
                    line.words[-1].end_ms = new_end
                for word in line.words:
                    word.start_ms = min(int(word.start_ms), max(0, new_end - 40))
                    word.end_ms = min(max(int(word.end_ms), int(word.start_ms) + 40), new_end)
            self._refresh_row(row)
            changed = True
        self.table.viewport().update()
        if changed:
            self.timesChanged.emit()

    def set_to_playhead(self) -> None:
        rows = self.selected_rows() or list(range(len(self._lines)))
        for row in rows:
            line = self._lines[row]
            duration = line.duration_ms if line.duration_ms > 0 else 2000
            line.start_ms = self._playhead_ms
            line.end_ms = self._playhead_ms + duration
            line.words = []
            self._refresh_row(row)
        if rows:
            self.timesChanged.emit()

    def clear_times(self) -> None:
        rows = self.selected_rows() or list(range(len(self._lines)))
        for row in rows:
            line = self._lines[row]
            line.start_ms = None
            line.end_ms = None
            line.words = []
            self._refresh_row(row)
        if rows:
            self.timesChanged.emit()
