"""Main application window."""

from __future__ import annotations

from pathlib import Path

from PyQt6.QtCore import Qt
from PyQt6.QtGui import QKeySequence, QShortcut
from PyQt6.QtWidgets import (
    QApplication,
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QFileDialog,
    QFormLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMainWindow,
    QMenu,
    QMessageBox,
    QPlainTextEdit,
    QProgressBar,
    QPushButton,
    QSplitter,
    QTabWidget,
    QTextEdit,
    QVBoxLayout,
    QWidget,
)

from .. import __app_name__
from ..aligner import AlignWorker
from ..audio_loader import SUPPORTED_AUDIO, PeaksWorker, WaveformCache, ffmpeg_exe
from ..formats import (
    load_lyrics_file,
    ms_to_clock,
    normalize_timings,
    render_lrc,
    render_srt,
    split_raw_lines,
)
from ..models import LyricLine
from ..player import AudioPlayer
from ..project import (
    PROJECT_FILTER,
    PROJECT_SUFFIX,
    load_project as read_project_file,
    save_project as write_project_file,
)
from .controls import PlayerControls
from .icon import app_icon
from .preview import KaraokePreview
from .table import TimestampTable
from .tap_panel import TapPanel
from .theme import Theme, build_stylesheet, dark_theme, light_theme
from .video_export import VideoExportDialog
from .waveform import WaveformWidget
from .widgets import Card, HintLabel

_LYRIC_SUFFIXES = {".txt", ".lrc", ".srt"}


class AlignOptionsDialog(QDialog):
    """Small dialog for choosing the Whisper model and language."""

    _MODELS = [
        ("tiny — tercepat", "tiny"),
        ("base — seimbang", "base"),
        ("small — disarankan", "small"),
        ("medium — paling akurat (berat)", "medium"),
    ]
    _LANGUAGES = [
        ("Deteksi otomatis", "auto"),
        ("Indonesia", "id"),
        ("Inggris", "en"),
        ("Jepang", "ja"),
        ("Korea", "ko"),
        ("Spanyol", "es"),
        ("Prancis", "fr"),
        ("Jerman", "de"),
        ("Melayu", "ms"),
    ]

    def __init__(self, has_lyrics: bool, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setWindowTitle("Auto-Align dengan Whisper")
        self.setMinimumWidth(440)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(22, 20, 22, 18)
        layout.setSpacing(12)

        title = QLabel("Auto-Align AI (offline)")
        title.setObjectName("AppTitle")
        layout.addWidget(title)
        layout.addWidget(
            HintLabel(
                "faster-whisper berjalan sepenuhnya di komputer ini. "
                "Model diunduh sekali saat penggunaan pertama, lalu bisa dipakai offline."
            )
        )

        form = QFormLayout()
        form.setSpacing(10)
        self.model_combo = QComboBox()
        for label, value in self._MODELS:
            self.model_combo.addItem(label, value)
        self.model_combo.setCurrentIndex(2)
        form.addRow("Model", self.model_combo)

        self.language_combo = QComboBox()
        for label, value in self._LANGUAGES:
            self.language_combo.addItem(label, value)
        form.addRow("Bahasa vokal", self.language_combo)
        layout.addLayout(form)

        if not has_lyrics:
            layout.addWidget(
                HintLabel(
                    "Belum ada teks lirik: transkripsi Whisper akan dipakai sebagai baris lirik. "
                    "Tempel lirik terlebih dahulu untuk hasil yang paling akurat."
                )
            )

        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel
        )
        buttons.button(QDialogButtonBox.StandardButton.Ok).setText("Mulai Auto-Align")
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)

    def values(self) -> tuple[str, str]:
        return str(self.model_combo.currentData()), str(self.language_combo.currentData())


class MainWindow(QMainWindow):
    def __init__(self) -> None:
        super().__init__()
        self.settings = self._load_settings()
        self._dark = self.settings.value("theme", "dark") != "light"
        self.theme: Theme = dark_theme() if self._dark else light_theme()

        self.lines: list[LyricLine] = []
        self.audio_path = ""
        self.project_path = ""
        self._duration_ms = 0
        self.tap_index = 0
        self._tap_history: list[list[LyricLine]] = []
        self._peaks_worker: PeaksWorker | None = None
        self._align_worker: AlignWorker | None = None
        self._waveform_cache = WaveformCache()
        self._text_shortcuts: list[QShortcut] = []
        self._syncing_text = False

        self.setWindowTitle(f"{__app_name__} — Studio Lirik & Timestamp")
        self.setWindowIcon(app_icon())
        self.resize(1420, 880)
        self.setMinimumSize(1120, 720)
        self.setAcceptDrops(True)

        self._build_ui()
        self._setup_player()
        self._setup_shortcuts()
        self._apply_theme()

        self._refresh_from_lines(update_editor=False)
        self._set_busy(False)
        self._update_audio_label()

    # ------------------------------------------------------------------ #
    # Settings
    # ------------------------------------------------------------------ #
    @staticmethod
    def _load_settings():
        from PyQt6.QtCore import QSettings

        return QSettings("LyricSync", "LyricSync")

    # ------------------------------------------------------------------ #
    # UI construction
    # ------------------------------------------------------------------ #
    def _build_ui(self) -> None:
        root = QWidget()
        root.setObjectName("Root")
        outer = QVBoxLayout(root)
        outer.setContentsMargins(20, 18, 20, 12)
        outer.setSpacing(14)
        outer.addWidget(self._build_header())

        self.splitter = QSplitter(Qt.Orientation.Horizontal)
        self.splitter.setChildrenCollapsible(False)
        self.splitter.setHandleWidth(14)
        self.splitter.addWidget(self._build_left_panel())
        self.splitter.addWidget(self._build_right_panel())
        self.splitter.setStretchFactor(0, 3)
        self.splitter.setStretchFactor(1, 2)
        self.splitter.setSizes([800, 560])
        outer.addWidget(self.splitter, 1)

        self.setCentralWidget(root)
        self._build_statusbar()

    def _build_header(self) -> QWidget:
        header = QWidget()
        layout = QHBoxLayout(header)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(10)

        titles = QVBoxLayout()
        titles.setSpacing(1)
        title = QLabel(__app_name__)
        title.setObjectName("AppTitle")
        self.audio_label = QLabel("Belum ada audio · tarik file ke jendela ini")
        self.audio_label.setObjectName("AppSubtitle")
        titles.addWidget(title)
        titles.addWidget(self.audio_label)
        layout.addLayout(titles)
        layout.addStretch(1)

        self.theme_button = QPushButton("☀")
        self.theme_button.setObjectName("Ghost")
        self.theme_button.setFixedSize(38, 38)
        self.theme_button.setToolTip("Ganti tema terang / gelap")
        self.theme_button.clicked.connect(self.toggle_theme)
        layout.addWidget(self.theme_button)

        self.open_button = QPushButton("Buka Audio")
        self.open_button.setObjectName("Primary")
        self.open_button.setToolTip("Muat file audio (Ctrl+O)")
        self.open_button.clicked.connect(self.open_audio)
        layout.addWidget(self.open_button)

        self.import_button = QPushButton("Impor Lirik")
        self.import_button.setToolTip("Impor .txt, .lrc atau .srt (Ctrl+I)")
        self.import_button.clicked.connect(self.import_lyrics)
        layout.addWidget(self.import_button)

        self.align_button = QPushButton("Auto-Align AI")
        self.align_button.setToolTip("Deteksi vokal offline dan buat timestamp (Ctrl+Shift+A)")
        self.align_button.clicked.connect(self.auto_align)
        layout.addWidget(self.align_button)

        self.project_button = QPushButton("Proyek")
        self.project_button.setToolTip("Buka atau simpan sesi proyek (.lsync)")
        project_menu = QMenu(self)
        project_menu.addAction("Buka proyek…", self.open_project)
        project_menu.addAction("Simpan proyek", self.save_project)
        project_menu.addAction("Simpan sebagai…", self.save_project_as)
        self.project_button.setMenu(project_menu)
        layout.addWidget(self.project_button)

        self.cancel_align_button = QPushButton("Batal")
        self.cancel_align_button.setObjectName("Ghost")
        self.cancel_align_button.setVisible(False)
        self.cancel_align_button.clicked.connect(self._cancel_align)
        layout.addWidget(self.cancel_align_button)

        self.export_button = QPushButton("Ekspor")
        self.export_button.setToolTip("Ekspor LRC, Enhanced LRC, SRT atau video")
        menu = self._build_export_menu()
        self.export_button.setMenu(menu)
        layout.addWidget(self.export_button)
        return header

    def _build_export_menu(self):
        menu = QMenu(self)
        menu.addAction("LRC standar (.lrc)", self.export_lrc)
        menu.addAction("Enhanced LRC — per kata (.lrc)", self.export_enhanced_lrc)
        menu.addAction("SubRip subtitle (.srt)", self.export_srt)
        menu.addSeparator()
        menu.addAction("Video lirik (.mp4 / .mov / .webm)…", self.export_video)
        return menu

    def _build_left_panel(self) -> QWidget:
        panel = QWidget()
        layout = QVBoxLayout(panel)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(14)

        audio_card = Card("PEMUTAR AUDIO")
        self.waveform = WaveformWidget()
        self.controls = PlayerControls()
        audio_card.add_widget(self.waveform, 1)
        audio_card.add_widget(self.controls)
        layout.addWidget(audio_card, 1)

        editor_card = Card("LIRIK & TIMESTAMP")
        self.tabs = QTabWidget()
        self.raw_editor = QPlainTextEdit()
        self.raw_editor.setPlaceholderText(
            "Tempel lirik mentah di sini — satu baris untuk setiap baris lirik.\n\n"
            "Setiap baris akan diberi timestamp saat kamu menekan Spasi di panel kanan "
            "atau menjalankan Auto-Align AI."
        )
        self.raw_editor.setTabChangesFocus(True)
        self.raw_editor.textChanged.connect(self._update_dirty_label)

        raw_tab = QWidget()
        raw_layout = QVBoxLayout(raw_tab)
        raw_layout.setContentsMargins(10, 10, 10, 10)
        raw_layout.setSpacing(8)
        raw_layout.addWidget(self.raw_editor, 1)
        apply_row = QHBoxLayout()
        apply_row.setSpacing(10)
        self.apply_button = QPushButton("Terapkan Lirik")
        self.apply_button.setObjectName("Primary")
        self.apply_button.setToolTip("Pakai teks di atas sebagai daftar baris lirik (Ctrl+Enter)")
        self.apply_button.clicked.connect(self.apply_raw_text)
        self.dirty_label = QLabel("")
        self.dirty_label.setObjectName("Hint")
        apply_row.addWidget(self.apply_button)
        apply_row.addWidget(self.dirty_label, 1)
        raw_layout.addLayout(apply_row)

        self.table = TimestampTable()
        self.table.timesChanged.connect(self._on_times_changed)
        self.table.playRowRequested.connect(self.play_from_row)

        self.tabs.addTab(raw_tab, "Teks Lirik")
        self.tabs.addTab(self.table, "Timestamp")
        editor_card.add_widget(self.tabs, 1)
        layout.addWidget(editor_card, 2)
        return panel

    def _build_right_panel(self) -> QWidget:
        panel = QWidget()
        layout = QVBoxLayout(panel)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(14)

        preview_card = Card("PRATINJAU LANGSUNG")
        self.preview = KaraokePreview()
        preview_card.add_widget(self.preview, 1)
        preview_card.add_widget(
            HintLabel("Spasi = tandai · ↓ = akhiri baris · Ctrl+Space = putar/jeda · ←/→ = geser 1 detik")
        )
        layout.addWidget(preview_card, 1)

        self.tap_panel = TapPanel()
        self.tap_panel.markRequested.connect(self.tap_mark)
        self.tap_panel.endRequested.connect(self.end_line)
        self.tap_panel.undoRequested.connect(self.undo_tap)
        layout.addWidget(self.tap_panel)
        return panel

    def _build_statusbar(self) -> None:
        status = self.statusBar()
        status.showMessage("Siap. Muat file audio untuk memulai.")
        self.progress_bar = QProgressBar()
        self.progress_bar.setRange(0, 0)
        self.progress_bar.setTextVisible(False)
        self.progress_bar.setFixedWidth(160)
        self.progress_bar.setVisible(False)
        status.addPermanentWidget(self.progress_bar)

    # ------------------------------------------------------------------ #
    # Player wiring
    # ------------------------------------------------------------------ #
    def _setup_player(self) -> None:
        self.player = AudioPlayer(self)
        self.player.positionChanged.connect(self._on_position)
        self.player.durationChanged.connect(self._on_duration)
        self.player.stateChanged.connect(self._on_state)
        self.player.errorOccurred.connect(self._on_player_error)

        self.controls.playPauseRequested.connect(self.player.toggle)
        self.controls.stopRequested.connect(self.player.stop)
        self.controls.seekRequested.connect(self.player.seek)
        self.controls.rateChanged.connect(self.player.set_rate)
        self.waveform.seekRequested.connect(self.player.seek)

    def _setup_shortcuts(self) -> None:
        self._bind("Space", self.tap_mark, text_sensitive=True)
        self._bind("Down", self.end_line, text_sensitive=True)
        self._bind("Left", lambda: self._seek_relative(-1000), text_sensitive=True)
        self._bind("Right", lambda: self._seek_relative(1000), text_sensitive=True)
        self._bind("Ctrl+Z", self.undo_tap, text_sensitive=True)
        self._bind("Ctrl+O", self.open_audio)
        self._bind("Ctrl+I", self.import_lyrics)
        self._bind("Ctrl+Shift+A", self.auto_align)
        self._bind("Ctrl+Shift+S", self.save_project)
        self._bind("Ctrl+Shift+O", self.open_project)
        self._bind("Ctrl+Return", self.apply_raw_text)
        self._bind("Ctrl+S", self.export_lrc)
        self._bind("Ctrl+Space", self.player.toggle)

        app = QApplication.instance()
        if app is not None:
            app.focusChanged.connect(self._on_focus_changed)

    def _bind(self, sequence: str, handler, text_sensitive: bool = False) -> None:
        shortcut = QShortcut(QKeySequence(sequence), self)
        shortcut.activated.connect(handler)
        if text_sensitive:
            self._text_shortcuts.append(shortcut)

    def _on_focus_changed(self, _old, new) -> None:
        editing = isinstance(new, (QLineEdit, QPlainTextEdit, QTextEdit)) or new is self.table.table
        for shortcut in self._text_shortcuts:
            shortcut.setEnabled(not editing)

    def _seek_relative(self, delta_ms: int) -> None:
        if self.player.has_source:
            self.player.seek(self.player.position() + delta_ms)

    def play_from_row(self, row: int) -> None:
        """Play the loaded audio starting at the selected line's start time."""

        if not (0 <= row < len(self.lines)):
            return
        if not self.player.has_source:
            self.statusBar().showMessage(
                "Muat file audio terlebih dahulu untuk memutar dari timestamp.", 4000
            )
            return
        line = self.lines[row]
        if line.start_ms is None:
            self.statusBar().showMessage(
                f"Baris {row + 1} belum punya waktu mulai — isi timestamp atau tandai dulu.",
                4000,
            )
            return
        start = int(line.start_ms)
        self.table.select_row(row)
        self.player.play_from(start)
        self.statusBar().showMessage(
            f"Memutar dari baris {row + 1} · {ms_to_clock(start)}", 3000
        )

    # ------------------------------------------------------------------ #
    # Theme
    # ------------------------------------------------------------------ #
    def _apply_theme(self) -> None:
        self.setStyleSheet(build_stylesheet(self.theme))
        self.waveform.set_theme(self.theme)
        self.preview.set_theme(self.theme)
        self.table.set_theme(self.theme)
        self.theme_button.setText("☀" if self._dark else "☾")
        self.theme_button.setToolTip(
            "Ganti ke tema terang" if self._dark else "Ganti ke tema gelap"
        )

    def toggle_theme(self) -> None:
        self._dark = not self._dark
        self.theme = dark_theme() if self._dark else light_theme()
        self.settings.setValue("theme", "dark" if self._dark else "light")
        self._apply_theme()

    # ------------------------------------------------------------------ #
    # Audio
    # ------------------------------------------------------------------ #
    def _dialog_dir(self) -> str:
        value = str(self.settings.value("last_dir", "") or "")
        return value if value and Path(value).is_dir() else ""

    def _remember_file(self, path: str) -> None:
        parent = str(Path(path).parent)
        self.settings.setValue("last_dir", parent)

    def open_audio(self) -> None:
        path, _ = QFileDialog.getOpenFileName(
            self,
            "Pilih file audio",
            self._dialog_dir(),
            "File audio (*.mp3 *.wav *.flac *.ogg *.m4a *.aac *.opus *.wma);;Semua file (*)",
        )
        if path:
            self.load_audio(path)

    def load_audio(self, path: str) -> None:
        suffix = Path(path).suffix.lower()
        if suffix not in SUPPORTED_AUDIO:
            self.statusBar().showMessage(f"Format {suffix or 'tidak dikenal'} mungkin tidak didukung.", 5000)
        self.audio_path = path
        self._remember_file(path)
        self.player.load(path)
        self.waveform.clear()
        self._duration_ms = 0
        self.controls.set_duration(0)
        self.tap_index = self._current_index()
        self.preview.set_position(0)
        self.waveform.set_position(0)
        self.audio_label.setText(Path(path).name)
        self._update_window_title()
        self.statusBar().showMessage(f"Memuat audio: {Path(path).name}")

        cached = self._waveform_cache.get(path)
        if cached:
            peaks, duration = cached
            self.waveform.set_peaks(peaks, duration)
            if duration > 0 and not self._duration_ms:
                self.waveform.set_duration(duration)
            self.statusBar().showMessage("Waveform siap.", 4000)
            return
        self._start_peaks(path)

    def _start_peaks(self, path: str) -> None:
        if self._peaks_worker is not None and self._peaks_worker.isRunning():
            self._peaks_worker.wait(50)
        worker = PeaksWorker(path, self)
        worker.finished_ok.connect(lambda peaks, duration, p=path: self._on_peaks(p, peaks, duration))
        worker.failed.connect(self._on_peaks_failed)
        self._peaks_worker = worker
        worker.start()

    def _on_peaks(self, path: str, peaks: list[float], duration_ms: int) -> None:
        self._waveform_cache.put(path, peaks, duration_ms)
        if path != self.audio_path:
            return
        self.waveform.set_peaks(peaks, duration_ms)
        if duration_ms > 0 and not self._duration_ms:
            self.waveform.set_duration(duration_ms)
        self.statusBar().showMessage("Waveform siap.", 4000)

    def _on_peaks_failed(self, message: str) -> None:
        self.statusBar().showMessage(
            "Waveform tidak dapat dibuat (FFmpeg/soundfile tidak tersedia) — pemutaran tetap bisa dipakai.",
            8000,
        )
        _ = message

    def _on_duration(self, duration_ms: int) -> None:
        if duration_ms <= 0:
            return
        self._duration_ms = duration_ms
        self.controls.set_duration(duration_ms)
        self.waveform.set_duration(duration_ms)
        self._update_audio_label()

    def _on_position(self, position_ms: int) -> None:
        self.waveform.set_position(position_ms)
        self.controls.set_position(position_ms)
        self.preview.set_position(position_ms)
        self.table.set_playhead(position_ms)

    def _on_state(self, state: str) -> None:
        self.controls.set_playing(state == "playing")

    def _on_player_error(self, message: str) -> None:
        self.statusBar().showMessage(f"Pemutaran gagal: {message}", 8000)

    def _update_audio_label(self) -> None:
        if not self.audio_path:
            self.audio_label.setText("Belum ada audio · tarik file ke jendela ini")
            return
        name = Path(self.audio_path).name
        if self._duration_ms:
            total = self._duration_ms // 1000
            name += f"  ·  {total // 60:02d}:{total % 60:02d}"
        self.audio_label.setText(name)

    # ------------------------------------------------------------------ #
    # Lyrics
    # ------------------------------------------------------------------ #
    def import_lyrics(self) -> None:
        path, _ = QFileDialog.getOpenFileName(
            self,
            "Impor lirik",
            self._dialog_dir(),
            "Lirik (*.txt *.lrc *.srt);;Teks (*.txt);;LRC (*.lrc);;SRT (*.srt);;Semua file (*)",
        )
        if path:
            self._load_lyrics_path(path)

    def _load_lyrics_path(self, path: str) -> None:
        try:
            lines = load_lyrics_file(path)
        except OSError as exc:
            QMessageBox.warning(self, "Impor Lirik", f"File tidak dapat dibaca:\n{exc}")
            return
        if not lines:
            QMessageBox.warning(self, "Impor Lirik", "Tidak ada baris lirik yang ditemukan di file tersebut.")
            return
        self._remember_file(path)
        self.lines = lines
        self._tap_history.clear()
        self._refresh_from_lines(update_editor=True)
        self.statusBar().showMessage(f"{len(lines)} baris lirik dimuat dari {Path(path).name}.", 5000)

    def apply_raw_text(self, *_args) -> None:
        texts = split_raw_lines(self.raw_editor.toPlainText())
        if not texts:
            self.statusBar().showMessage("Teks lirik masih kosong.", 4000)
            return
        previous = self.lines
        merged: list[LyricLine] = []
        for index, text in enumerate(texts):
            if index < len(previous) and previous[index].text == text:
                merged.append(previous[index].copy())
            else:
                merged.append(LyricLine(text=text))
        self.lines = merged
        self._tap_history.clear()
        self._refresh_from_lines(update_editor=False)
        self.statusBar().showMessage(f"{len(merged)} baris lirik diterapkan.", 4000)

    def _refresh_from_lines(self, update_editor: bool) -> None:
        if update_editor:
            self._syncing_text = True
            self.raw_editor.setPlainText("\n".join(line.text for line in self.lines))
            self._syncing_text = False
        if self.lines:
            self.tap_index = min(max(0, self.tap_index), len(self.lines) - 1)
        else:
            self.tap_index = 0
        self.table.set_lines(self.lines)
        self.table.select_row(self.tap_index)
        self.preview.set_lines(self.lines)
        self.preview.update()
        self.tap_panel.set_state(self.lines, self.tap_index)
        self.tap_panel.set_undo_enabled(bool(self._tap_history))
        self._update_dirty_label()

    def _current_index(self) -> int:
        if not self.lines:
            return 0
        for index, line in enumerate(self.lines):
            if line.start_ms is None or line.end_ms is None:
                return index
        return len(self.lines) - 1

    def _update_dirty_label(self) -> None:
        if self._syncing_text:
            return
        current = "\n".join(line.text for line in self.lines).strip()
        typed = self.raw_editor.toPlainText().strip()
        if typed and typed != current:
            self.dirty_label.setText("● perubahan belum diterapkan")
        else:
            self.dirty_label.setText("")

    def _on_times_changed(self) -> None:
        self.preview.update()
        self.tap_panel.set_state(self.lines, self._current_index())
        self.statusBar().showMessage("Timestamp diperbarui.", 2500)

    # ------------------------------------------------------------------ #
    # Tap sync
    # ------------------------------------------------------------------ #
    def tap_mark(self) -> None:
        if not self.lines:
            self.statusBar().showMessage("Belum ada lirik. Tempel teks lirik terlebih dahulu.", 4000)
            return
        if not self.player.has_source:
            self.statusBar().showMessage("Muat file audio terlebih dahulu.", 4000)
            return
        if all(line.is_synced for line in self.lines):
            self.statusBar().showMessage(
                "Semua baris sudah tersinkron. Sunting waktu di tabel bila perlu.", 5000
            )
            return
        index = self._current_index()
        line = self.lines[index]
        position = self.player.position()

        if line.start_ms is not None and line.end_ms is None and position <= line.start_ms:
            self.statusBar().showMessage(
                f"Posisi audio ({ms_to_clock(position)}) sebelum awal baris — geser audio ke depan dulu.",
                5000,
            )
            return

        self._push_undo()
        if line.start_ms is None:
            line.start_ms = position
            self.tap_index = index
            message = f"Baris {index + 1}: mulai {ms_to_clock(position)}"
        else:
            line.end_ms = max(int(line.start_ms) + 100, position)
            self.tap_index = min(index + 1, len(self.lines) - 1)
            message = f"Baris {index + 1}: selesai {ms_to_clock(line.end_ms)}"
        self._after_sync(message)

    def end_line(self) -> None:
        if not self.lines or not self.player.has_source:
            if not self.lines:
                self.statusBar().showMessage("Belum ada lirik.", 3000)
            else:
                self.statusBar().showMessage("Muat file audio terlebih dahulu.", 3000)
            return
        if all(line.is_synced for line in self.lines):
            self.statusBar().showMessage(
                "Semua baris sudah tersinkron. Sunting waktu di tabel bila perlu.", 5000
            )
            return
        index = self._current_index()
        line = self.lines[index]
        if line.start_ms is None:
            self.statusBar().showMessage("Tandai awal baris dulu dengan tombol Spasi.", 4000)
            return
        position = self.player.position()
        if position <= line.start_ms:
            self.statusBar().showMessage("Posisi audio masih di awal baris — putar audio lebih dulu.", 4000)
            return
        self._push_undo()
        line.end_ms = position
        self.tap_index = min(index + 1, len(self.lines) - 1)
        self._after_sync(f"Baris {index + 1}: selesai {ms_to_clock(position)}")

    def _push_undo(self) -> None:
        self._tap_history.append([line.copy() for line in self.lines])
        if len(self._tap_history) > 80:
            self._tap_history.pop(0)

    def _after_sync(self, message: str) -> None:
        self.tap_index = self._current_index()
        self.table.set_lines(self.lines)
        self.table.select_row(self.tap_index)
        self.preview.set_lines(self.lines)
        self.preview.update()
        self.tap_panel.set_state(self.lines, self.tap_index)
        self.tap_panel.set_undo_enabled(True)
        self.statusBar().showMessage(message, 4000)

    def undo_tap(self) -> None:
        if not self._tap_history:
            return
        self.lines = self._tap_history.pop()
        self.tap_index = self._current_index()
        self.table.set_lines(self.lines)
        self.table.select_row(self.tap_index)
        self.preview.set_lines(self.lines)
        self.preview.update()
        self.tap_panel.set_state(self.lines, self.tap_index)
        self.tap_panel.set_undo_enabled(bool(self._tap_history))
        self.statusBar().showMessage("Penandaan terakhir dibatalkan.", 3000)

    # ------------------------------------------------------------------ #
    # Auto alignment
    # ------------------------------------------------------------------ #
    def auto_align(self) -> None:
        if self._align_worker is not None and self._align_worker.isRunning():
            return
        if not self.audio_path:
            QMessageBox.warning(self, "Auto-Align", "Muat file audio terlebih dahulu.")
            return
        if not self.lines and not self.raw_editor.toPlainText().strip():
            QMessageBox.warning(
                self,
                "Auto-Align",
                "Tempel atau impor lirik terlebih dahulu, lalu jalankan auto-align.",
            )
            return
        if self.lines:
            self.apply_raw_text()

        dialog = AlignOptionsDialog(bool(self.lines), self)
        if dialog.exec() != QDialog.DialogCode.Accepted:
            return
        model, language = dialog.values()

        self._set_busy(True, "Menyiapkan auto-align...")
        worker = AlignWorker(
            self.audio_path,
            self.raw_editor.toPlainText(),
            model,
            language,
            self,
        )
        worker.progress.connect(lambda message: self.statusBar().showMessage(message))
        worker.finished_ok.connect(self._on_align_done)
        worker.failed.connect(self._on_align_failed)
        self._align_worker = worker
        worker.start()

    def _cancel_align(self) -> None:
        if self._align_worker is not None and self._align_worker.isRunning():
            self._align_worker.cancel()
            self.cancel_align_button.setEnabled(False)
            self.statusBar().showMessage("Membatalkan auto-align...", 4000)

    def _on_align_done(self, lines: list[LyricLine]) -> None:
        self._set_busy(False)
        self.lines = list(lines)
        self._tap_history.clear()
        self.tap_index = self._current_index()
        self._refresh_from_lines(update_editor=True)
        synced = sum(1 for line in self.lines if line.start_ms is not None)
        self.statusBar().showMessage(
            f"Auto-align selesai: {len(self.lines)} baris, {synced} memiliki timestamp.",
            8000,
        )

    def _on_align_failed(self, message: str) -> None:
        self._set_busy(False)
        if message.strip() == "Auto-align dibatalkan.":
            self.statusBar().showMessage("Auto-align dibatalkan.", 4000)
            return
        self.statusBar().showMessage("Auto-align gagal.", 6000)
        box = QMessageBox(self)
        box.setIcon(QMessageBox.Icon.Warning)
        box.setWindowTitle("Auto-Align")
        box.setText("Auto-align tidak dapat diselesaikan.")
        box.setInformativeText(message)
        box.exec()

    def _set_busy(self, busy: bool, message: str = "") -> None:
        self.align_button.setEnabled(not busy)
        self.cancel_align_button.setVisible(busy)
        self.cancel_align_button.setEnabled(busy)
        self.progress_bar.setVisible(busy)
        if busy:
            self.progress_bar.setRange(0, 0)
        if message:
            self.statusBar().showMessage(message)

    # ------------------------------------------------------------------ #
    # Project save / open
    # ------------------------------------------------------------------ #
    def open_project(self) -> None:
        path, _ = QFileDialog.getOpenFileName(
            self,
            "Buka proyek",
            self._dialog_dir(),
            f"{PROJECT_FILTER};;Semua file (*)",
        )
        if path:
            self.load_project_file(path)

    def load_project_file(self, path: str) -> None:
        try:
            data = read_project_file(path)
        except (OSError, ValueError) as exc:
            QMessageBox.warning(self, "Buka Proyek", f"Proyek tidak dapat dibuka:\n{exc}")
            return

        self._remember_file(path)
        self.project_path = str(path)
        self._tap_history.clear()
        self._reset_audio()

        self.lines = data.lines
        self.tap_index = self._current_index()
        self._refresh_from_lines(update_editor=True)

        audio_exists = bool(data.audio_path) and Path(data.audio_path).is_file()
        if audio_exists:
            self.load_audio(data.audio_path)
        elif data.audio_path:
            self.audio_label.setText("Audio proyek tidak ditemukan · buka audio secara manual")
        self._update_window_title()

        synced = sum(1 for line in self.lines if line.is_synced)
        if data.audio_path and not audio_exists:
            self.statusBar().showMessage(
                f"Proyek dimuat, tetapi audio tidak ditemukan: {data.audio_path}", 10000
            )
        else:
            self.statusBar().showMessage(
                f"Proyek dimuat: {len(self.lines)} baris, {synced} tersinkron.", 6000
            )

    def save_project(self) -> None:
        if not self.project_path:
            self.save_project_as()
            return
        self._write_current_project(self.project_path)

    def save_project_as(self) -> None:
        if not self.lines and not self.audio_path:
            QMessageBox.information(
                self,
                "Simpan Proyek",
                "Belum ada audio atau lirik untuk disimpan.",
            )
            return
        if self.project_path:
            stem = Path(self.project_path).stem
        elif self.audio_path:
            stem = Path(self.audio_path).stem
        else:
            stem = "proyek"
        default_path = str(Path(self._dialog_dir() or str(Path.home())) / f"{stem}{PROJECT_SUFFIX}")
        path, _ = QFileDialog.getSaveFileName(
            self,
            "Simpan proyek",
            default_path,
            f"{PROJECT_FILTER};;Semua file (*)",
        )
        if not path:
            return
        if Path(path).suffix.lower() != PROJECT_SUFFIX:
            path = str(Path(path).with_suffix(PROJECT_SUFFIX))
        self._write_current_project(path)

    def _write_current_project(self, path: str) -> None:
        try:
            write_project_file(path, self.audio_path, self.lines)
        except OSError as exc:
            QMessageBox.warning(self, "Simpan Proyek", f"Proyek tidak dapat disimpan:\n{exc}")
            return
        self.project_path = str(path)
        self._remember_file(path)
        self._update_window_title()
        self.statusBar().showMessage(f"Proyek tersimpan: {path}", 6000)

    def _reset_audio(self) -> None:
        self.player.unload()
        self.waveform.clear()
        self.audio_path = ""
        self._duration_ms = 0
        self.controls.set_duration(0)
        self.preview.set_position(0)
        self.audio_label.setText("Belum ada audio · tarik file ke jendela ini")
        self._update_window_title()

    def _update_window_title(self) -> None:
        parts = [__app_name__]
        if self.audio_path:
            parts.insert(0, Path(self.audio_path).name)
        if self.project_path:
            parts.insert(0, Path(self.project_path).name)
        self.setWindowTitle(" — ".join(parts))

    # ------------------------------------------------------------------ #
    # Export
    # ------------------------------------------------------------------ #
    def export_lrc(self) -> None:
        self._export_text("lrc")

    def export_enhanced_lrc(self) -> None:
        self._export_text("lrc_enhanced")

    def export_srt(self) -> None:
        self._export_text("srt")

    def _export_text(self, kind: str) -> None:
        if not self.lines:
            QMessageBox.warning(self, "Ekspor", "Belum ada lirik untuk diekspor.")
            return
        lines = normalize_timings(self.lines, self._duration_ms)
        synced = [line for line in lines if line.start_ms is not None and (line.text or "").strip()]
        if not synced and kind != "lrc":
            QMessageBox.warning(
                self,
                "Ekspor",
                "Belum ada baris yang memiliki timestamp. Tandai waktu atau jalankan auto-align dulu.",
            )
            return

        if kind == "srt":
            content = render_srt(lines)
            suffix, file_filter = ".srt", "SubRip (*.srt)"
        elif kind == "lrc_enhanced":
            content = render_lrc(lines, enhanced=True)
            suffix, file_filter = ".lrc", "LRC (*.lrc)"
        else:
            content = render_lrc(lines)
            suffix, file_filter = ".lrc", "LRC (*.lrc)"
        if not content.strip():
            QMessageBox.warning(
                self,
                "Ekspor",
                "Belum ada baris dengan timestamp. Tandai waktu atau jalankan auto-align dulu.",
            )
            return

        stem = Path(self.audio_path).stem if self.audio_path else "lirik"
        if kind == "lrc_enhanced":
            stem += "_enhanced"
        default_path = str(Path(self._dialog_dir() or str(Path.home())) / f"{stem}{suffix}")
        path, _ = QFileDialog.getSaveFileName(self, "Simpan lirik", default_path, f"{file_filter};;Semua file (*)")
        if not path:
            return
        if Path(path).suffix.lower() != suffix:
            path = str(Path(path).with_suffix(suffix))
        try:
            Path(path).write_text(content, encoding="utf-8")
        except OSError as exc:
            QMessageBox.warning(self, "Ekspor", f"File tidak dapat disimpan:\n{exc}")
            return
        self._remember_file(path)
        self.statusBar().showMessage(f"Tersimpan: {path}", 8000)

    def export_video(self) -> None:
        if not self.lines:
            QMessageBox.warning(self, "Ekspor Video", "Belum ada lirik untuk diekspor.")
            return
        if not any(line.start_ms is not None for line in self.lines):
            QMessageBox.warning(
                self,
                "Ekspor Video",
                "Belum ada baris yang memiliki timestamp. Tandai waktu atau jalankan auto-align dulu.",
            )
            return
        if not ffmpeg_exe():
            QMessageBox.warning(
                self,
                "Ekspor Video",
                "FFmpeg tidak ditemukan.\n\nInstal FFmpeg dan pastikan ada di PATH, "
                "atau jalankan: pip install imageio-ffmpeg",
            )
            return
        last_end = max((int(line.end_ms or 0) for line in self.lines), default=0)
        duration = max(self._duration_ms, last_end)
        VideoExportDialog(self.lines, duration, self.audio_path, self).exec()

    # ------------------------------------------------------------------ #
    # Drag & drop and lifecycle
    # ------------------------------------------------------------------ #
    def dragEnterEvent(self, event) -> None:  # noqa: N802 - Qt API
        if event.mimeData().hasUrls():
            event.acceptProposedAction()

    def dropEvent(self, event) -> None:  # noqa: N802 - Qt API
        urls = [url for url in event.mimeData().urls() if url.toLocalFile()]
        for url in urls:
            if Path(url.toLocalFile()).suffix.lower() == PROJECT_SUFFIX:
                self.load_project_file(url.toLocalFile())
                event.acceptProposedAction()
                return
        audio_done = False
        lyrics_done = False
        for url in urls:
            path = url.toLocalFile()
            if not path:
                continue
            suffix = Path(path).suffix.lower()
            if suffix in SUPPORTED_AUDIO:
                if not audio_done:
                    self.load_audio(path)
                    audio_done = True
            elif suffix in _LYRIC_SUFFIXES:
                if not lyrics_done:
                    self._load_lyrics_path(path)
                    lyrics_done = True
        if audio_done or lyrics_done:
            event.acceptProposedAction()

    def closeEvent(self, event) -> None:  # noqa: N802 - Qt API
        for worker in (self._peaks_worker, self._align_worker):
            if worker is not None and worker.isRunning():
                if hasattr(worker, "cancel"):
                    worker.cancel()
                worker.wait(3000)
        self.player.stop()
        super().closeEvent(event)
