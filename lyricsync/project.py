"""Project persistence for LyricSync (.lsync files)."""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path

from .models import LyricLine, LyricWord

PROJECT_SUFFIX = ".lsync"
PROJECT_FILTER = "Proyek LyricSync (*.lsync)"
_FORMAT = "lyricsync-project"
_VERSION = 1


class ProjectError(ValueError):
    """Raised when a .lsync file cannot be read."""


@dataclass
class ProjectData:
    audio_path: str = ""
    lines: list[LyricLine] = field(default_factory=list)


def _optional_ms(value) -> int | None:
    if value is None or value == "":
        return None
    try:
        return max(0, int(round(float(value))))
    except (TypeError, ValueError):
        return None


def serialize_lines(lines: list[LyricLine]) -> list[dict]:
    payload: list[dict] = []
    for line in lines:
        words = [
            {"text": word.text, "start": int(word.start_ms), "end": int(word.end_ms)}
            for word in line.words
            if (word.text or "").strip()
        ]
        payload.append(
            {
                "text": line.text,
                "start": None if line.start_ms is None else int(line.start_ms),
                "end": None if line.end_ms is None else int(line.end_ms),
                "words": words,
            }
        )
    return payload


def deserialize_lines(raw) -> list[LyricLine]:
    if raw is None:
        return []
    if not isinstance(raw, list):
        raise ProjectError("Daftar lirik pada file proyek tidak valid.")
    lines: list[LyricLine] = []
    for item in raw:
        if not isinstance(item, dict):
            continue
        text = str(item.get("text", ""))
        if not text.strip():
            continue
        words: list[LyricWord] = []
        for word in item.get("words") or []:
            if not isinstance(word, dict):
                continue
            word_text = str(word.get("text", "")).strip()
            if not word_text:
                continue
            start = _optional_ms(word.get("start")) or 0
            end = _optional_ms(word.get("end")) or 0
            words.append(LyricWord(word_text, start, max(start, end)))
        lines.append(
            LyricLine(
                text,
                _optional_ms(item.get("start")),
                _optional_ms(item.get("end")),
                words,
            )
        )
    return lines


def save_project(path: str, audio_path: str, lines: list[LyricLine]) -> None:
    """Write the current session to ``path`` as UTF-8 JSON."""

    payload = {
        "format": _FORMAT,
        "version": _VERSION,
        "saved_at": datetime.now().isoformat(timespec="seconds"),
        "audio": {
            "path": str(audio_path or ""),
            "name": Path(audio_path).name if audio_path else "",
        },
        "lines": serialize_lines(lines),
    }
    Path(path).write_text(
        json.dumps(payload, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )


def load_project(path: str) -> ProjectData:
    """Read a ``.lsync`` project, raising :class:`ProjectError` when invalid."""

    source = Path(path)
    try:
        raw = json.loads(source.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise ProjectError(f"File proyek bukan JSON yang valid: {exc}") from exc
    if not isinstance(raw, dict) or raw.get("format") != _FORMAT:
        raise ProjectError("File ini bukan proyek LyricSync (.lsync).")
    try:
        version = int(raw.get("version", _VERSION))
    except (TypeError, ValueError):
        version = _VERSION
    if version > _VERSION:
        raise ProjectError(
            "Proyek ini dibuat oleh versi LyricSync yang lebih baru. "
            "Perbarui aplikasi untuk membukanya."
        )

    audio = raw.get("audio") or {}
    audio_path = str(audio.get("path") or "") if isinstance(audio, dict) else ""
    return ProjectData(audio_path=audio_path, lines=deserialize_lines(raw.get("lines")))
