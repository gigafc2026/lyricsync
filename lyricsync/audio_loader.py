"""Peak extraction for the waveform view.

The waveform is built from decoded PCM samples. FFmpeg is used when available
(system install or the bundled binary shipped by ``imageio-ffmpeg``), with
``soundfile`` as a fallback for WAV/FLAC/OGG files.
"""

from __future__ import annotations

import shutil
import subprocess
from pathlib import Path

from PyQt6.QtCore import QThread, pyqtSignal

SUPPORTED_AUDIO = {".mp3", ".wav", ".flac", ".ogg", ".m4a", ".aac", ".opus", ".wma"}


def ffmpeg_exe() -> str | None:
    """Return an FFmpeg executable path, or ``None`` when unavailable."""

    found = shutil.which("ffmpeg")
    if found:
        return found
    try:
        import imageio_ffmpeg

        return imageio_ffmpeg.get_ffmpeg_exe()
    except Exception:
        return None


def _decode_ffmpeg(path: str, sample_rate: int = 8000):
    import numpy as np

    exe = ffmpeg_exe()
    if not exe:
        raise RuntimeError("FFmpeg tidak ditemukan")
    command = [
        exe,
        "-v",
        "error",
        "-i",
        path,
        "-vn",
        "-f",
        "f32le",
        "-ac",
        "1",
        "-ar",
        str(sample_rate),
        "-",
    ]
    completed = subprocess.run(command, capture_output=True, check=False)
    if completed.returncode != 0 or not completed.stdout:
        message = completed.stderr.decode("utf-8", "ignore").strip() or "audio tidak dapat dibaca"
        raise RuntimeError(message)
    return np.frombuffer(completed.stdout, dtype=np.float32), sample_rate


def _decode_soundfile(path: str):
    import numpy as np
    import soundfile as sf

    data, sample_rate = sf.read(path, dtype="float32", always_2d=True)
    if data.size == 0:
        raise RuntimeError("audio kosong")
    return np.ascontiguousarray(data.mean(axis=1)), int(sample_rate)


def _compute_peaks(samples, buckets: int) -> list[float]:
    import numpy as np

    if samples.size == 0:
        return []
    count = int(min(buckets, samples.size))
    edges = np.linspace(0, samples.size, count + 1, dtype=np.int64)
    peaks = []
    for index in range(count):
        chunk = samples[edges[index] : edges[index + 1]]
        peaks.append(float(np.max(np.abs(chunk))) if chunk.size else 0.0)
    maximum = max(peaks) or 1.0
    return [min(1.0, value / maximum) for value in peaks]


def extract_peaks(path: str, buckets: int = 1800) -> tuple[list[float], int]:
    """Return ``(peaks, duration_ms)`` for an audio file."""

    try:
        samples, sample_rate = _decode_ffmpeg(path)
    except Exception:
        samples, sample_rate = _decode_soundfile(path)
    if sample_rate <= 0 or samples.size == 0:
        raise RuntimeError("audio kosong")
    duration_ms = int(round(samples.size / sample_rate * 1000))
    return _compute_peaks(samples, buckets), duration_ms


class PeaksWorker(QThread):
    """Build waveform peaks in the background."""

    finished_ok = pyqtSignal(object, int)
    failed = pyqtSignal(str)

    def __init__(self, path: str, parent=None) -> None:
        super().__init__(parent)
        self._path = path

    def run(self) -> None:  # pragma: no cover - depends on audio codecs
        try:
            peaks, duration_ms = extract_peaks(self._path)
            self.finished_ok.emit(peaks, duration_ms)
        except Exception as exc:
            self.failed.emit(str(exc))


class WaveformCache:
    """Tiny on-disk-free cache so switching files does not re-decode eagerly."""

    def __init__(self, limit: int = 6) -> None:
        self._limit = limit
        self._store: dict[str, tuple[list[float], int]] = {}

    def get(self, path: str) -> tuple[list[float], int] | None:
        try:
            stat = Path(path).stat()
        except OSError:
            return None
        key = f"{path}|{stat.st_mtime_ns}|{stat.st_size}"
        return self._store.get(key)

    def put(self, path: str, peaks: list[float], duration_ms: int) -> None:
        try:
            stat = Path(path).stat()
        except OSError:
            return
        key = f"{path}|{stat.st_mtime_ns}|{stat.st_size}"
        self._store[key] = (peaks, duration_ms)
        while len(self._store) > self._limit:
            self._store.pop(next(iter(self._store)))
