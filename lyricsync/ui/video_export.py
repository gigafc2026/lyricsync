"""Render the karaoke preview into a video file using FFmpeg."""

from __future__ import annotations

import subprocess
import tempfile
from dataclasses import dataclass
from pathlib import Path

from PyQt6.QtCore import QRectF, QThread, pyqtSignal
from PyQt6.QtGui import QColor, QImage, QPainter
from PyQt6.QtWidgets import (
    QCheckBox,
    QColorDialog,
    QComboBox,
    QDialog,
    QFileDialog,
    QFormLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMessageBox,
    QProgressBar,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from ..audio_loader import ffmpeg_exe
from ..formats import normalize_timings
from ..models import LyricLine
from .lyric_render import RenderStyle, paint_lyrics
from .widgets import HintLabel

_RESOLUTIONS = [
    ("1920 × 1080  (16:9)", (1920, 1080)),
    ("1080 × 1920  (9:16 · Reels/TikTok)", (1080, 1920)),
    ("1080 × 1080  (1:1)", (1080, 1080)),
    ("1280 × 720  (16:9)", (1280, 720)),
]


@dataclass
class VideoOptions:
    output_path: str
    container: str
    width: int
    height: int
    fps: int
    transparent: bool
    background: str
    text_color: str
    active_color: str
    audio_path: str | None


def _contrast_colors(background: str) -> tuple[str, str]:
    color = QColor(background)
    luma = 0.299 * color.red() + 0.587 * color.green() + 0.114 * color.blue()
    if luma > 150:
        return "#111827", "#3B5BDB"
    return "#FFFFFF", "#8AA4FF"


class VideoExportWorker(QThread):
    progress = pyqtSignal(int, int)
    finished_ok = pyqtSignal(str)
    failed = pyqtSignal(str)

    def __init__(
        self,
        options: VideoOptions,
        lines: list[LyricLine],
        duration_ms: int,
        parent=None,
    ) -> None:
        super().__init__(parent)
        self._options = options
        self._lines = normalize_timings(lines, duration_ms)
        last_end = max((int(line.end_ms or 0) for line in self._lines), default=0)
        self._duration_ms = max(1200, int(duration_ms or 0), last_end + 900)
        self._cancel = False

    def cancel(self) -> None:
        self._cancel = True

    def _build_command(self) -> list[str]:
        exe = ffmpeg_exe()
        if not exe:
            raise RuntimeError(
                "FFmpeg tidak ditemukan.\n\n"
                "Instal FFmpeg, atau jalankan: pip install imageio-ffmpeg"
            )
        options = self._options
        command = [
            exe,
            "-y",
            "-v",
            "error",
            "-f",
            "rawvideo",
            "-pix_fmt",
            "rgba",
            "-s",
            f"{options.width}x{options.height}",
            "-r",
            str(options.fps),
            "-i",
            "-",
        ]
        has_audio = bool(options.audio_path)
        if has_audio:
            command += ["-i", options.audio_path or ""]

        if options.transparent and options.container == "webm":
            command += ["-c:v", "libvpx-vp9", "-pix_fmt", "yuva420p", "-b:v", "0", "-crf", "28"]
            if has_audio:
                command += ["-c:a", "libopus", "-b:a", "160k"]
        elif options.transparent:
            command += ["-c:v", "prores_ks", "-profile:v", "4444", "-pix_fmt", "yuva444p10le"]
            if has_audio:
                command += ["-c:a", "pcm_s16le"]
        else:
            command += ["-c:v", "libx264", "-preset", "veryfast", "-crf", "18", "-pix_fmt", "yuv420p"]
            if has_audio:
                command += ["-c:a", "aac", "-b:a", "192k"]
        if has_audio:
            command += ["-shortest"]
        command.append(options.output_path)
        return command

    def run(self) -> None:  # pragma: no cover - requires FFmpeg
        try:
            self._render()
        except Exception as exc:  # noqa: BLE001 - reported to the dialog
            self.failed.emit(str(exc))

    def _render(self) -> None:
        options = self._options
        command = self._build_command()
        total_frames = max(1, int(round(self._duration_ms / 1000 * options.fps)))
        style = RenderStyle(
            text_color=QColor(options.text_color),
            active_color=QColor(options.active_color),
            dim_color=QColor(options.text_color),
            font_family="Segoe UI",
            font_px=max(16, int(min(options.width, options.height) * 0.075)),
            max_width_ratio=0.86,
        )
        margin_x = options.width * 0.07
        margin_y = options.height * 0.09

        stderr_file = tempfile.TemporaryFile()
        process = subprocess.Popen(
            command,
            stdin=subprocess.PIPE,
            stdout=subprocess.DEVNULL,
            stderr=stderr_file,
        )
        progress_step = max(1, total_frames // 150)
        try:
            for frame in range(total_frames):
                if self._cancel:
                    break
                position = int(frame / options.fps * 1000)
                image = QImage(options.width, options.height, QImage.Format.Format_ARGB32_Premultiplied)
                if options.transparent:
                    image.fill(QColor(0, 0, 0, 0))
                else:
                    image.fill(QColor(options.background))
                painter = QPainter(image)
                painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
                painter.setRenderHint(QPainter.RenderHint.TextAntialiasing, True)
                paint_lyrics(
                    painter,
                    QRectF(
                        margin_x,
                        margin_y,
                        options.width - 2 * margin_x,
                        options.height - 2 * margin_y,
                    ),
                    self._lines,
                    position,
                    style,
                )
                painter.end()
                data = image.constBits().asstring(image.sizeInBytes())
                assert process.stdin is not None
                process.stdin.write(data)
                if frame % progress_step == 0:
                    self.progress.emit(frame, total_frames)
        except (BrokenPipeError, OSError) as exc:
            self._terminate(process)
            stderr_file.seek(0)
            detail = stderr_file.read().decode("utf-8", "ignore").strip()
            raise RuntimeError(f"FFmpeg berhenti: {detail[-600:] or exc}") from exc
        finally:
            if process.stdin is not None and not process.stdin.closed:
                try:
                    process.stdin.close()
                except OSError:
                    pass
            return_code = process.wait()
            stderr_file.seek(0)
            error_text = stderr_file.read().decode("utf-8", "ignore").strip()
            stderr_file.close()

        if self._cancel:
            self._remove_output()
            self.failed.emit("Ekspor video dibatalkan.")
            return
        if return_code != 0:
            self._remove_output()
            raise RuntimeError(f"FFmpeg gagal (kode {return_code}):\n{error_text[-800:]}")
        self.progress.emit(total_frames, total_frames)
        self.finished_ok.emit(options.output_path)

    def _remove_output(self) -> None:
        try:
            Path(self._options.output_path).unlink(missing_ok=True)
        except OSError:
            pass

    @staticmethod
    def _terminate(process: subprocess.Popen) -> None:
        try:
            process.kill()
        except OSError:
            pass


class VideoExportDialog(QDialog):
    def __init__(
        self,
        lines: list[LyricLine],
        duration_ms: int,
        audio_path: str = "",
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.setWindowTitle("Ekspor Video Lirik")
        self.setModal(True)
        self.setMinimumWidth(560)
        self._lines = lines
        self._duration_ms = duration_ms
        self._audio_path = audio_path
        self._worker: VideoExportWorker | None = None
        self._background = "#0E1116"
        self._closing = False
        self._cancel_requested = False

        layout = QVBoxLayout(self)
        layout.setContentsMargins(22, 20, 22, 18)
        layout.setSpacing(14)

        title = QLabel("Ekspor Video Lirik")
        title.setObjectName("AppTitle")
        layout.addWidget(title)
        layout.addWidget(
            HintLabel(
                "FFmpeg merender animasi karaoke yang sama dengan pratinjau. "
                "Video transparan cocok untuk ditimpa di atas footage lain."
            )
        )

        form = QFormLayout()
        form.setSpacing(10)
        self.resolution_combo = QComboBox()
        for label, (width, height) in _RESOLUTIONS:
            self.resolution_combo.addItem(label, (width, height))
        form.addRow("Resolusi", self.resolution_combo)

        self.format_combo = QComboBox()
        self.format_combo.addItem("MP4 · latar polos", "mp4")
        self.format_combo.addItem("MOV · transparan (ProRes 4444)", "mov")
        self.format_combo.addItem("WebM · transparan (VP9 alpha)", "webm")
        form.addRow("Format", self.format_combo)

        self.color_button = QPushButton()
        self.color_button.setFixedHeight(32)
        self.color_button.clicked.connect(self._pick_color)
        form.addRow("Warna latar", self.color_button)

        self.fps_combo = QComboBox()
        for fps in (24, 30, 60):
            self.fps_combo.addItem(f"{fps} fps", fps)
        self.fps_combo.setCurrentIndex(1)
        form.addRow("Frame rate", self.fps_combo)

        self.audio_checkbox = QCheckBox("Sertakan audio asli")
        self.audio_checkbox.setChecked(bool(audio_path))
        self.audio_checkbox.setEnabled(bool(audio_path))
        form.addRow("Audio", self.audio_checkbox)

        output_row = QHBoxLayout()
        output_row.setSpacing(8)
        self.output_edit = QLineEdit()
        self.output_edit.setPlaceholderText("Lokasi file video…")
        browse = QPushButton("Pilih…")
        browse.clicked.connect(self._pick_output)
        output_row.addWidget(self.output_edit, 1)
        output_row.addWidget(browse)
        form.addRow("Simpan ke", output_row)
        layout.addLayout(form)

        self.note = HintLabel("")
        layout.addWidget(self.note)

        self.progress = QProgressBar()
        self.progress.setTextVisible(False)
        self.progress.setRange(0, 100)
        self.progress.setVisible(False)
        layout.addWidget(self.progress)

        self.status = HintLabel("")
        layout.addWidget(self.status)

        buttons = QHBoxLayout()
        buttons.addStretch(1)
        self.cancel_button = QPushButton("Batal")
        self.cancel_button.clicked.connect(self._on_cancel)
        self.start_button = QPushButton("Mulai Ekspor")
        self.start_button.setObjectName("Primary")
        self.start_button.clicked.connect(self._start_export)
        buttons.addWidget(self.cancel_button)
        buttons.addWidget(self.start_button)
        layout.addLayout(buttons)

        self.format_combo.currentIndexChanged.connect(self._on_format_changed)
        self.resolution_combo.currentIndexChanged.connect(self._update_output_defaults)
        self._update_color_button()
        self._on_format_changed()

    # ------------------------------------------------------------------ #
    # Dialog helpers
    # ------------------------------------------------------------------ #
    @property
    def _container(self) -> str:
        return str(self.format_combo.currentData())

    @property
    def _transparent(self) -> bool:
        return self._container != "mp4"

    def _pick_color(self) -> None:
        color = QColorDialog.getColor(QColor(self._background), self, "Warna latar video")
        if color.isValid():
            self._background = color.name()
            self._update_color_button()

    def _update_color_button(self) -> None:
        color = QColor(self._background)
        text_color = "#111827" if color.lightness() > 150 else "#FFFFFF"
        self.color_button.setText(self._background.upper())
        self.color_button.setStyleSheet(
            f"background-color: {self._background}; color: {text_color}; "
            "border: 1px solid rgba(127,127,127,0.4); border-radius: 8px;"
        )

    def _on_format_changed(self) -> None:
        self.color_button.setEnabled(not self._transparent)
        if self._transparent:
            self.note.setText(
                "Latar transparan dirender ke MOV (ProRes 4444) atau WebM (VP9 alpha). "
                "Video transparan tidak memakai warna latar."
            )
        else:
            self.note.setText("Latar polos dirender ke MP4 (H.264) dengan warna latar yang dipilih.")
        self._update_output_defaults()

    def _update_output_defaults(self) -> None:
        suffix = self._container
        current = self.output_edit.text().strip()
        if current:
            self.output_edit.setText(str(Path(current).with_suffix(f".{suffix}")))
        else:
            base = Path(self._audio_path).with_suffix("") if self._audio_path else Path.home() / "lirik"
            self.output_edit.setText(str(base) + f"_lirik.{suffix}")

    def _pick_output(self) -> None:
        suffix = self._container
        filters = {
            "mp4": "Video MP4 (*.mp4)",
            "mov": "Video MOV (*.mov)",
            "webm": "Video WebM (*.webm)",
        }
        path, _ = QFileDialog.getSaveFileName(
            self,
            "Simpan video",
            self.output_edit.text().strip(),
            filters.get(suffix, "Semua file (*)"),
        )
        if path:
            self.output_edit.setText(str(Path(path).with_suffix(f".{suffix}")))

    def _set_controls_enabled(self, enabled: bool) -> None:
        for widget in (
            self.resolution_combo,
            self.format_combo,
            self.color_button,
            self.fps_combo,
            self.audio_checkbox,
            self.output_edit,
        ):
            widget.setEnabled(enabled)
        self.start_button.setEnabled(enabled)
        if enabled:
            self._on_format_changed()

    def _start_export(self) -> None:
        if not any(line.start_ms is not None for line in self._lines):
            QMessageBox.warning(self, "Ekspor Video", "Belum ada baris lirik yang memiliki timestamp.")
            return
        path_text = self.output_edit.text().strip()
        if not path_text:
            QMessageBox.warning(self, "Ekspor Video", "Tentukan lokasi file video terlebih dahulu.")
            return
        output = Path(path_text).with_suffix(f".{self._container}")
        try:
            output.parent.mkdir(parents=True, exist_ok=True)
        except OSError as exc:
            QMessageBox.warning(self, "Ekspor Video", f"Folder tujuan tidak dapat dibuat:\n{exc}")
            return

        width, height = self.resolution_combo.currentData()
        if self._transparent:
            text_color, active_color = "#FFFFFF", "#8AA4FF"
            transparent = True
            background = "#000000"
        else:
            text_color, active_color = _contrast_colors(self._background)
            transparent = False
            background = self._background

        options = VideoOptions(
            output_path=str(output),
            container=self._container,
            width=int(width),
            height=int(height),
            fps=int(self.fps_combo.currentData()),
            transparent=transparent,
            background=background,
            text_color=text_color,
            active_color=active_color,
            audio_path=self._audio_path if self.audio_checkbox.isChecked() else None,
        )
        self._set_controls_enabled(False)
        self.progress.setRange(0, 100)
        self.progress.setValue(0)
        self.progress.setVisible(True)
        self.status.setText("Merender frame video…")
        self.start_button.setText("Merender…")
        self.cancel_button.setText("Batalkan ekspor")

        self._worker = VideoExportWorker(options, self._lines, self._duration_ms, self)
        self._worker.progress.connect(self._on_progress)
        self._worker.finished_ok.connect(self._on_finished)
        self._worker.failed.connect(self._on_failed)
        self._worker.start()

    def _on_progress(self, frame: int, total: int) -> None:
        if total <= 0:
            return
        self.progress.setValue(int(frame / total * 100))
        self.status.setText(f"Merender frame {frame:,} dari {total:,}…".replace(",", "."))

    def _on_finished(self, path: str) -> None:
        if self._closing:
            return
        self.progress.setValue(100)
        self.status.setText("Selesai.")
        QMessageBox.information(self, "Ekspor Video", f"Video berhasil disimpan:\n{path}")
        self.accept()

    def _on_failed(self, message: str) -> None:
        if self._closing:
            return
        self.progress.setVisible(False)
        self.start_button.setText("Mulai Ekspor")
        self.cancel_button.setText("Batal")
        self._set_controls_enabled(True)
        if self._cancel_requested:
            self._cancel_requested = False
            self.status.setText("Ekspor dibatalkan.")
            return
        self.status.setText("")
        QMessageBox.warning(self, "Ekspor Video", message)

    def _on_cancel(self) -> None:
        if self._worker is not None and self._worker.isRunning():
            self._cancel_requested = True
            self._worker.cancel()
            self.status.setText("Membatalkan…")
            self.cancel_button.setEnabled(False)
            return
        self.reject()

    def closeEvent(self, event) -> None:  # noqa: N802 - Qt API
        self._closing = True
        if self._worker is not None and self._worker.isRunning():
            self._worker.cancel()
            self._worker.wait(10000)
        super().closeEvent(event)
