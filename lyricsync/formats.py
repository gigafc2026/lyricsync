"""Parsing and serialising lyric documents (plain text, LRC, Enhanced LRC, SRT)."""

from __future__ import annotations

import re
from pathlib import Path

from .models import LyricLine, LyricWord

_LINE_TAG = re.compile(r"\[(\d{1,3}):(\d{1,2}(?:[.:]\d{1,3})?)\]")
_WORD_TAG = re.compile(r"<(\d{1,3}):(\d{1,2}(?:[.:]\d{1,3})?)>")
_SRT_TIME = re.compile(r"(\d{1,2}):(\d{1,2}):(\d{1,2})[,.] (\d{1,3})")
_WORD_RE = re.compile(r"\W", re.UNICODE)


# --------------------------------------------------------------------------- #
# Time formatting / parsing
# --------------------------------------------------------------------------- #
def ms_to_lrc(ms: int) -> str:
    """Format milliseconds as LRC timestamp ``mm:ss.xx``."""

    centis = int(round(max(0, int(ms)) / 10.0))
    minutes, rem = divmod(centis, 6000)
    seconds, cs = divmod(rem, 100)
    return f"{minutes:02d}:{seconds:02d}.{cs:02d}"


def ms_to_srt(ms: int) -> str:
    """Format milliseconds as SRT timestamp ``HH:MM:SS,mmm``."""

    value = max(0, int(round(ms)))
    hours, rem = divmod(value, 3_600_000)
    minutes, rem = divmod(rem, 60_000)
    seconds, millis = divmod(rem, 1000)
    return f"{hours:02d}:{minutes:02d}:{seconds:02d},{millis:03d}"


def ms_to_clock(ms: int) -> str:
    """Format milliseconds for the editor table: ``mm:ss.mmm``."""

    value = max(0, int(round(ms)))
    minutes, rem = divmod(value, 60_000)
    seconds, millis = divmod(rem, 1000)
    return f"{minutes:02d}:{seconds:02d}.{millis:03d}"


def parse_time(text: str) -> int | None:
    """Parse ``mm:ss.mmm`` / ``hh:mm:ss`` / seconds into milliseconds."""

    if text is None:
        return None
    value = str(text).strip().replace(",", ".").replace(";", ".")
    if not value:
        return None
    parts = value.split(":")
    if len(parts) > 3:
        return None
    try:
        seconds = float(parts[-1])
        minutes = int(parts[-2]) if len(parts) >= 2 else 0
        hours = int(parts[-3]) if len(parts) == 3 else 0
    except ValueError:
        return None
    if seconds < 0 or minutes < 0 or hours < 0:
        return None
    return int(round((hours * 3600 + minutes * 60 + seconds) * 1000))


# --------------------------------------------------------------------------- #
# Text handling
# --------------------------------------------------------------------------- #
def split_raw_lines(text: str) -> list[str]:
    """Split a raw lyric document into non empty, trimmed lines."""

    normalised = (text or "").replace("\r\n", "\n").replace("\r", "\n")
    return [line.strip() for line in normalised.split("\n") if line.strip()]


def character_weight(word: str) -> int:
    return max(1, len(_WORD_RE.sub("", word)))


def distribute_words(line: LyricLine) -> list[LyricWord]:
    """Return word timings for a line, evenly weighted by word length."""

    if line.words:
        return [word.copy() for word in line.words]
    text = (line.text or "").strip()
    if not text:
        return []
    start = int(line.start_ms or 0)
    end = int(line.end_ms) if line.end_ms is not None and line.end_ms > start else start + 2500
    tokens = text.split()
    weights = [character_weight(token) for token in tokens]
    total = sum(weights) or 1
    span = max(1, end - start)
    words: list[LyricWord] = []
    cumulative = 0
    cursor = start
    for index, (token, weight) in enumerate(zip(tokens, weights)):
        cumulative += weight
        word_end = start + int(round(span * cumulative / total))
        if index == len(tokens) - 1:
            word_end = end
        word_end = max(cursor + 40, word_end)
        words.append(LyricWord(token, cursor, word_end))
        cursor = word_end
    return words


def normalize_timings(lines: list[LyricLine], duration_ms: int = 0) -> list[LyricLine]:
    """Return copies with missing line ends resolved and word times clamped."""

    out = [line.copy() for line in lines]
    for index, line in enumerate(out):
        if line.start_ms is None:
            continue
        line.start_ms = max(0, int(line.start_ms))
        next_start = next(
            (item.start_ms for item in out[index + 1 :] if item.start_ms is not None),
            None,
        )
        end = line.end_ms
        if end is None or int(end) <= line.start_ms:
            end = next_start if next_start is not None and next_start > line.start_ms else line.start_ms + 2500
        if next_start is not None and next_start > line.start_ms:
            end = min(int(end), int(next_start))
        if duration_ms and duration_ms > line.start_ms:
            end = min(int(end), int(duration_ms))
        line.end_ms = max(line.start_ms + 100, int(end))

        if line.words:
            words: list[LyricWord] = []
            for word in line.words:
                word_start = min(max(int(word.start_ms), line.start_ms), line.end_ms)
                word_end = min(max(int(word.end_ms), word_start), line.end_ms)
                if word_end > word_start:
                    words.append(LyricWord(word.text, word_start, word_end))
            line.words = words
    return out


# --------------------------------------------------------------------------- #
# Exporters
# --------------------------------------------------------------------------- #
def render_lrc(lines: list[LyricLine], enhanced: bool = False) -> str:
    """Render standard or enhanced (word level) LRC."""

    rows: list[str] = []
    for line in normalize_timings(lines):
        if line.start_ms is None:
            continue
        text = (line.text or "").strip()
        if not text:
            continue
        if enhanced:
            words = distribute_words(line)
            chunks = [f"<{ms_to_lrc(word.start_ms)}>{word.text}" for word in words]
            rows.append(f"[{ms_to_lrc(line.start_ms)}]" + " ".join(chunks))
        else:
            rows.append(f"[{ms_to_lrc(line.start_ms)}]{text}")
    return "\n".join(rows) + ("\n" if rows else "")


def render_srt(lines: list[LyricLine]) -> str:
    """Render SubRip subtitles with start/end timestamps."""

    rows: list[str] = []
    index = 1
    for line in normalize_timings(lines):
        if line.start_ms is None:
            continue
        text = (line.text or "").strip()
        if not text:
            continue
        rows.append(str(index))
        rows.append(f"{ms_to_srt(line.start_ms)} --> {ms_to_srt(line.end_ms)}")
        rows.append(text)
        rows.append("")
        index += 1
    return "\n".join(rows)


# --------------------------------------------------------------------------- #
# Importers
# --------------------------------------------------------------------------- #
def _tag_ms(match: re.Match[str]) -> int:
    minutes = int(match.group(1))
    seconds = float(match.group(2).replace(":", "."))
    return int(round((minutes * 60 + seconds) * 1000))


def parse_lyric_document(text: str) -> list[LyricLine]:
    """Detect and parse LRC / Enhanced LRC / SRT / plain text."""

    raw = (text or "").replace("\r\n", "\n").replace("\r", "\n")
    if re.search(r"\d{1,2}:\d{1,2}:\d{1,2}[,.]\d{1,3}\s*-->\s*", raw):
        return _parse_srt(raw)
    if _LINE_TAG.search(raw):
        return _parse_lrc(raw)
    return [LyricLine(text=line) for line in split_raw_lines(raw)]


def _parse_srt(raw: str) -> list[LyricLine]:
    lines: list[LyricLine] = []
    blocks = re.split(r"\n\s*\n", raw.strip())
    for block in blocks:
        rows = [row.strip().lstrip("\ufeff") for row in block.split("\n")]
        timing_index = next((i for i, row in enumerate(rows) if "-->" in row), None)
        if timing_index is None:
            continue
        matches = re.findall(_SRT_TIME, rows[timing_index])
        if len(matches) < 2:
            continue

        def to_ms(parts: tuple[str, str, str, str]) -> int:
            hours, minutes, seconds, fraction = parts
            millis = int(fraction.ljust(3, "0")[:3])
            return (int(hours) * 3600 + int(minutes) * 60 + int(seconds)) * 1000 + millis

        text = " ".join(row for row in rows[timing_index + 1 :] if row).strip()
        if text:
            lines.append(LyricLine(text=text, start_ms=to_ms(matches[0]), end_ms=to_ms(matches[1])))
    return lines


def _parse_lrc(raw: str) -> list[LyricLine]:
    parsed: list[LyricLine] = []
    for row in raw.split("\n"):
        tags = list(_LINE_TAG.finditer(row))
        if not tags:
            continue
        content = _LINE_TAG.sub("", row).strip()
        if not content:
            continue

        words: list[LyricWord] = []
        plain = content
        word_tags = list(_WORD_TAG.finditer(content))
        if word_tags:
            chunks: list[tuple[int, str]] = []
            for index, tag in enumerate(word_tags):
                stop = word_tags[index + 1].start() if index + 1 < len(word_tags) else len(content)
                segment = content[tag.end() : stop].strip()
                if segment:
                    chunks.append((_tag_ms(tag), segment))
            if chunks:
                for index, (start, segment) in enumerate(chunks):
                    if index + 1 < len(chunks):
                        end = chunks[index + 1][0]
                    else:
                        end = start + 400
                    words.append(LyricWord(segment, start, max(start + 40, end)))
                plain = " ".join(segment for _, segment in chunks)

        plain = plain.strip()
        if not plain:
            continue
        for tag in tags:
            parsed.append(
                LyricLine(
                    plain,
                    _tag_ms(tag),
                    None,
                    [word.copy() for word in words],
                )
            )

    parsed.sort(key=lambda item: item.start_ms if item.start_ms is not None else 0)
    for index, line in enumerate(parsed):
        next_start = parsed[index + 1].start_ms if index + 1 < len(parsed) else None
        if line.end_ms is None or line.end_ms <= (line.start_ms or 0):
            if next_start is not None and next_start > (line.start_ms or 0):
                line.end_ms = next_start
            else:
                line.end_ms = (line.start_ms or 0) + 4000
        if line.words:
            line.words[-1].end_ms = max(line.words[-1].start_ms + 40, min(line.words[-1].end_ms, line.end_ms))
    return parsed


def load_lyrics_file(path: str) -> list[LyricLine]:
    file_path = Path(path)
    try:
        text = file_path.read_text(encoding="utf-8-sig")
    except UnicodeDecodeError:
        text = file_path.read_text(encoding="latin-1")
    return parse_lyric_document(text)
