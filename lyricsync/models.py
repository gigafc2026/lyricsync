"""Data model for lyric lines and word level timings."""

from __future__ import annotations

from dataclasses import dataclass, field


@dataclass
class LyricWord:
    """A single word (or token) inside a lyric line."""

    text: str
    start_ms: int = 0
    end_ms: int = 0

    @property
    def duration_ms(self) -> int:
        return max(0, int(self.end_ms) - int(self.start_ms))

    def copy(self) -> "LyricWord":
        return LyricWord(self.text, int(self.start_ms), int(self.end_ms))


@dataclass
class LyricLine:
    """One lyric line, optionally with line and word timestamps."""

    text: str
    start_ms: int | None = None
    end_ms: int | None = None
    words: list[LyricWord] = field(default_factory=list)

    @property
    def is_synced(self) -> bool:
        return self.start_ms is not None and self.end_ms is not None

    @property
    def duration_ms(self) -> int:
        if self.start_ms is None or self.end_ms is None:
            return 0
        return max(0, int(self.end_ms) - int(self.start_ms))

    def copy(self) -> "LyricLine":
        return LyricLine(
            self.text,
            None if self.start_ms is None else int(self.start_ms),
            None if self.end_ms is None else int(self.end_ms),
            [word.copy() for word in self.words],
        )
