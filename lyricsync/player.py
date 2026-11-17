"""Thin wrapper around QtMultimedia's QMediaPlayer."""

from __future__ import annotations

from PyQt6.QtCore import QObject, QTimer, QUrl, pyqtSignal
from PyQt6.QtMultimedia import QAudioOutput, QMediaPlayer


class AudioPlayer(QObject):
    """Playback control with smooth position polling for the preview."""

    positionChanged = pyqtSignal(int)
    durationChanged = pyqtSignal(int)
    stateChanged = pyqtSignal(str)
    errorOccurred = pyqtSignal(str)
    rateChanged = pyqtSignal(float)

    def __init__(self, parent: QObject | None = None) -> None:
        super().__init__(parent)
        self._player = QMediaPlayer(self)
        self._output = QAudioOutput(self)
        self._output.setVolume(0.9)
        self._player.setAudioOutput(self._output)
        self._timer = QTimer(self)
        self._timer.setInterval(33)
        self._timer.timeout.connect(self._poll)
        self._player.positionChanged.connect(self._emit_position)
        self._player.durationChanged.connect(self._emit_duration)
        self._player.playbackStateChanged.connect(self._emit_state)
        self._player.errorOccurred.connect(self._on_error)
        self._rate = 1.0

    # ------------------------------------------------------------------ #
    # Loading
    # ------------------------------------------------------------------ #
    def load(self, path: str) -> None:
        self._timer.stop()
        self._player.setSource(QUrl.fromLocalFile(path))
        self._player.setPlaybackRate(self._rate)
        self.positionChanged.emit(0)
        self.stateChanged.emit("stopped")

    def unload(self) -> None:
        self.stop()
        self._player.setSource(QUrl())
        self.durationChanged.emit(0)

    # ------------------------------------------------------------------ #
    # Transport
    # ------------------------------------------------------------------ #
    def play(self) -> None:
        if self._player.source().isEmpty():
            return
        duration = self.duration()
        if duration > 0 and self._player.position() >= duration - 60:
            self._player.setPosition(0)
        self._player.play()
        self._timer.start()

    def pause(self) -> None:
        self._player.pause()
        self._timer.stop()
        self.positionChanged.emit(self.position())

    def toggle(self) -> None:
        if self.is_playing():
            self.pause()
        else:
            self.play()

    def stop(self) -> None:
        self._player.stop()
        self._timer.stop()
        self._player.setPosition(0)
        self.positionChanged.emit(0)
        self.stateChanged.emit("stopped")

    def play_from(self, position_ms: int) -> None:
        """Jump to ``position_ms`` and start playing right away."""

        if self._player.source().isEmpty():
            return
        duration = self.duration()
        target = max(0, int(position_ms))
        if duration > 0:
            target = min(target, max(0, duration - 1))
        self._player.setPosition(target)
        self.positionChanged.emit(target)
        self._player.play()
        self._timer.start()

    def seek(self, position_ms: int) -> None:
        duration = self.duration()
        target = max(0, int(position_ms))
        if duration > 0:
            target = min(target, duration)
        self._player.setPosition(target)
        self.positionChanged.emit(target)

    def set_rate(self, rate: float) -> None:
        self._rate = max(0.25, min(3.0, float(rate)))
        self._player.setPlaybackRate(self._rate)
        self.rateChanged.emit(self._rate)

    # ------------------------------------------------------------------ #
    # State
    # ------------------------------------------------------------------ #
    def position(self) -> int:
        return int(self._player.position())

    def duration(self) -> int:
        value = int(self._player.duration())
        return value if value > 0 else 0

    def is_playing(self) -> bool:
        return self._player.playbackState() == QMediaPlayer.PlaybackState.PlayingState

    @property
    def has_source(self) -> bool:
        return not self._player.source().isEmpty()

    # ------------------------------------------------------------------ #
    # Internals
    # ------------------------------------------------------------------ #
    def _poll(self) -> None:
        self.positionChanged.emit(self.position())
        if self._player.mediaStatus() == QMediaPlayer.MediaStatus.EndOfMedia:
            self._timer.stop()

    def _emit_position(self, position: int) -> None:
        self.positionChanged.emit(int(position))

    def _emit_duration(self, duration: int) -> None:
        self.durationChanged.emit(max(0, int(duration)))

    def _emit_state(self, state: QMediaPlayer.PlaybackState) -> None:
        if state == QMediaPlayer.PlaybackState.PlayingState:
            self.stateChanged.emit("playing")
        elif state == QMediaPlayer.PlaybackState.PausedState:
            self.stateChanged.emit("paused")
            self._timer.stop()
        else:
            self.stateChanged.emit("stopped")
            self._timer.stop()

    def _on_error(self, _error: QMediaPlayer.Error, message: str) -> None:
        self._timer.stop()
        self.errorOccurred.emit(message or "Pemutaran audio gagal.")
