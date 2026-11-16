"""Offline speech recognition and forced alignment using faster-whisper.

Whisper produces word level timestamps for the vocal; those words are then
matched against the user's lyric text with a sequence aligner. Words that were
not recognised are interpolated between their neighbours so every line ends up
with a usable start/end (and per-word) timing.
"""

from __future__ import annotations

import re
from difflib import SequenceMatcher

import numpy as np
from PyQt6.QtCore import QThread, pyqtSignal

from .formats import split_raw_lines
from .models import LyricLine, LyricWord

_TOKEN_RE = re.compile(r"[^\W_]+(?:'[^\W_]+)*", re.UNICODE)
_WHISPER_RATE = 16000


def _resample(samples: np.ndarray, source_rate: int, target_rate: int) -> np.ndarray:
    """Linear resampling, used when soundfile is the only decoder available."""

    if source_rate == target_rate or samples.size == 0:
        return samples.astype(np.float32, copy=False)
    target_size = max(1, int(round(samples.size / float(source_rate) * target_rate)))
    positions = np.linspace(0.0, samples.size - 1, target_size, dtype=np.float64)
    return np.interp(positions, np.arange(samples.size, dtype=np.float64), samples).astype(np.float32)


def _decode_pcm(path: str) -> np.ndarray:
    """Decode ``path`` to the mono 16 kHz float32 buffer Whisper expects.

    faster-whisper would otherwise decode through PyAV, whose API changes
    between releases (PyAV 19 dropped ``metadata_errors``). Decoding here keeps
    auto-align working with any installed PyAV version.
    """

    from .audio_loader import _decode_ffmpeg, _decode_soundfile

    try:
        samples, rate = _decode_ffmpeg(path, _WHISPER_RATE)
    except Exception:
        samples, rate = _decode_soundfile(path)
        samples = _resample(samples, rate, _WHISPER_RATE)
    return np.ascontiguousarray(samples, dtype=np.float32)


def _norm_tokens(text: str) -> list[str]:
    return [token.casefold() for token in _TOKEN_RE.findall(text or "")]


def _distribute_range(words: list[LyricWord], start: int, end: int) -> None:
    """Give ``words`` contiguous spans covering ``start``..``end``."""

    if not words:
        return
    start = max(0, int(start))
    minimum = len(words) * 90
    end = max(int(end), start + minimum)
    weights = [max(1, len(token)) for token in (word.text for word in words)]
    total = sum(weights) or 1
    cursor = start
    accumulated = 0
    for index, (word, weight) in enumerate(zip(words, weights)):
        accumulated += weight
        word_end = start + int(round((end - start) * accumulated / total))
        if index == len(words) - 1:
            word_end = end
        word_end = max(cursor + 40, word_end)
        word.start_ms = cursor
        word.end_ms = word_end
        cursor = word_end


def _fill_word_times(words: list[LyricWord]) -> bool:
    """Interpolate untimed words around recognised anchors. Returns success."""

    known = [index for index, word in enumerate(words) if word.end_ms > word.start_ms]
    if not known:
        return False

    first = known[0]
    if first > 0:
        base = words[first]
        step = max(120, base.end_ms - base.start_ms)
        _distribute_range(words[:first], max(0, base.start_ms - step * first), base.start_ms)

    for position in range(len(known) - 1):
        left, right = known[position], known[position + 1]
        if right - left > 1:
            _distribute_range(words[left + 1 : right], words[left].end_ms, words[right].start_ms)

    last = known[-1]
    if last < len(words) - 1:
        step = max(120, words[last].end_ms - words[last].start_ms)
        _distribute_range(
            words[last + 1 :],
            words[last].end_ms,
            words[last].end_ms + step * (len(words) - 1 - last),
        )
    return True


def _fill_missing_lines(lines: list[LyricLine], duration_ms: int) -> None:
    index = 0
    total = len(lines)
    while index < total:
        if lines[index].start_ms is not None:
            index += 1
            continue
        end_index = index
        while end_index < total and lines[end_index].start_ms is None:
            end_index += 1

        previous_end = lines[index - 1].end_ms if index > 0 else 0
        previous_end = int(previous_end or 0)
        if end_index < total:
            next_start = int(lines[end_index].start_ms or 0)
        elif duration_ms:
            next_start = int(duration_ms)
        else:
            next_start = previous_end + 3500 * (end_index - index)
        if next_start <= previous_end:
            next_start = previous_end + 1200 * (end_index - index)

        block = lines[index:end_index]
        weights = [max(1, len(line.text)) for line in block]
        weight_total = sum(weights) or 1
        span = next_start - previous_end
        cursor = previous_end
        accumulated = 0
        for line, weight in zip(block, weights):
            accumulated += weight
            line.start_ms = cursor
            line.end_ms = max(cursor + 150, previous_end + int(round(span * accumulated / weight_total)))
            cursor = line.end_ms
        index = end_index


def align_lyrics(
    lines_text: list[str],
    asr_words: list[tuple[str, int, int]],
    duration_ms: int = 0,
) -> list[LyricLine]:
    """Align known lyric lines to recognised word timestamps."""

    asr_tokens: list[str] = []
    asr_times: list[tuple[int, int]] = []
    for text, start, end in asr_words:
        tokens = _norm_tokens(text)
        for token in tokens:
            asr_tokens.append(token)
            asr_times.append((int(start), int(end)))

    line_words: list[list[LyricWord]] = []
    lyric_tokens: list[str] = []
    token_owner: list[tuple[int, int]] = []

    for line_index, line_text in enumerate(lines_text):
        words: list[LyricWord] = []
        for word_text in (line_text or "").split():
            word_index = len(words)
            words.append(LyricWord(word_text, 0, 0))
            for token in _norm_tokens(word_text):
                lyric_tokens.append(token)
                token_owner.append((line_index, word_index))
        line_words.append(words)

    spans: dict[tuple[int, int], tuple[int, int]] = {}
    if lyric_tokens and asr_tokens:
        matcher = SequenceMatcher(None, lyric_tokens, asr_tokens, autojunk=False)
        for block in matcher.get_matching_blocks():
            for offset in range(block.size):
                owner = token_owner[block.a + offset]
                start, end = asr_times[block.b + offset]
                if owner in spans:
                    previous = spans[owner]
                    spans[owner] = (min(previous[0], start), max(previous[1], end))
                else:
                    spans[owner] = (start, end)

    lines: list[LyricLine] = []
    for line_index, line_text in enumerate(lines_text):
        words = line_words[line_index]
        for word_index, word in enumerate(words):
            span = spans.get((line_index, word_index))
            if span:
                word.start_ms, word.end_ms = span
        if _fill_word_times(words):
            words = [word for word in words if word.end_ms > word.start_ms]
            if words:
                lines.append(
                    LyricLine(
                        line_text,
                        words[0].start_ms,
                        words[-1].end_ms,
                        [word.copy() for word in words],
                    )
                )
                continue
        lines.append(LyricLine(text=line_text))

    _fill_missing_lines(lines, duration_ms)

    for index, line in enumerate(lines):
        if line.start_ms is None:
            continue
        next_start = lines[index + 1].start_ms if index + 1 < len(lines) else None
        if next_start is not None and line.end_ms is not None and line.end_ms > next_start:
            line.end_ms = next_start
        if line.end_ms is not None and line.end_ms <= line.start_ms:
            line.end_ms = line.start_ms + 150
    return lines


def _segments_to_lines(
    segments: list[tuple[str, int, int, list[tuple[str, int, int]]]]
) -> list[LyricLine]:
    lines: list[LyricLine] = []
    for text, start, end, words in segments:
        clean = (text or "").strip()
        if not clean:
            continue
        line_words = [
            LyricWord(word_text, word_start, max(word_start + 40, word_end))
            for word_text, word_start, word_end in words
        ]
        lines.append(LyricLine(clean, start, max(start + 100, end), line_words))
    return lines


class AlignWorker(QThread):
    """Run Whisper transcription/alignment off the UI thread."""

    progress = pyqtSignal(str)
    finished_ok = pyqtSignal(object)
    failed = pyqtSignal(str)

    def __init__(
        self,
        audio_path: str,
        lyrics_text: str,
        model_size: str = "small",
        language: str = "auto",
        parent=None,
    ) -> None:
        super().__init__(parent)
        self._audio_path = audio_path
        self._lyrics_text = lyrics_text
        self._model_size = model_size
        self._language = language
        self._cancelled = False

    def cancel(self) -> None:
        self._cancelled = True

    def run(self) -> None:  # pragma: no cover - heavy native dependency
        try:
            self._execute()
        except Exception as exc:  # noqa: BLE001 - surfaced in the UI
            self.failed.emit(f"Auto-align gagal: {exc}")

    def _execute(self) -> None:
        try:
            from faster_whisper import WhisperModel
        except ImportError:
            self.failed.emit(
                "faster-whisper belum terpasang.\n\n"
                "Jalankan perintah berikut lalu coba lagi:\n"
                "    pip install -r requirements-whisper.txt"
            )
            return

        self.progress.emit(
            f"Menyiapkan model Whisper '{self._model_size}' "
            "(unduhan pertama membutuhkan koneksi internet)..."
        )
        model = WhisperModel(self._model_size, device="auto", compute_type="int8")
        if self._cancelled:
            self.failed.emit("Auto-align dibatalkan.")
            return

        language = None if self._language in ("", "auto", None) else self._language
        audio_input = self._audio_path
        try:
            audio_input = _decode_pcm(self._audio_path)
        except Exception as exc:
            # Fall back to faster-whisper's own decoder for unusual containers.
            self.progress.emit(
                f"Audio tidak dapat didekode sendiri ({exc}); memakai dekoder bawaan Whisper..."
            )

        asr_words: list[tuple[str, int, int]] = []
        segments: list[tuple[str, int, int, list[tuple[str, int, int]]]] = []
        total = 0.0
        for vad_filter in (True, False):
            segment_iter, info = model.transcribe(
                audio_input,
                language=language,
                word_timestamps=True,
                vad_filter=vad_filter,
                beam_size=5,
                condition_on_previous_text=False,
            )
            total = float(getattr(info, "duration", 0) or 0)
            detected = getattr(info, "language", None)
            if detected and not segments:
                self.progress.emit(f"Bahasa terdeteksi: {detected}. Menganalisis vokal...")

            asr_words = []
            segments = []
            for segment in segment_iter:
                if self._cancelled:
                    self.failed.emit("Auto-align dibatalkan.")
                    return
                segment_words: list[tuple[str, int, int]] = []
                for word in segment.words or []:
                    text = (word.word or "").strip()
                    if not text:
                        continue
                    item = (
                        text,
                        int(round(word.start * 1000)),
                        int(round(word.end * 1000)),
                    )
                    asr_words.append(item)
                    segment_words.append(item)
                segments.append(
                    (
                        (segment.text or "").strip(),
                        int(round(segment.start * 1000)),
                        int(round(segment.end * 1000)),
                        segment_words,
                    )
                )
                if total:
                    percent = min(100, int(segment.end / total * 100))
                    self.progress.emit(f"Mendeteksi vokal... {int(segment.end)}s ({percent}%)")
                else:
                    self.progress.emit(f"Mendeteksi vokal... {int(segment.end)}s")

            if asr_words or segments:
                break
            if vad_filter:
                self.progress.emit(
                    "Filter VAD tidak menemukan vokal; mencoba lagi tanpa filter VAD..."
                )

        if not asr_words and not segments:
            duration = f" (durasi audio {total:.1f} detik)" if total else ""
            self.failed.emit(
                f"Tidak ada suara yang terdeteksi pada file audio ini{duration}.\n\n"
                "Periksa apakah file benar-benar berisi vokal dan tidak senyap."
            )
            return

        raw_lines = split_raw_lines(self._lyrics_text)
        lines: list[LyricLine]
        if raw_lines:
            self.progress.emit("Menyelaraskan lirik dengan deteksi vokal...")
            lines = align_lyrics(raw_lines, asr_words, int(total * 1000))
            if not any(line.start_ms is not None for line in lines) and segments:
                lines = _segments_to_lines(segments)
        else:
            self.progress.emit("Menyusun baris lirik dari transkripsi...")
            lines = _segments_to_lines(segments)

        if not lines:
            self.failed.emit("Lirik tidak dapat diselaraskan dengan audio ini.")
            return
        self.progress.emit("Selesai.")
        self.finished_ok.emit(lines)
