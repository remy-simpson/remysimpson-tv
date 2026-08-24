from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass

from app.models import StreamConfig


@dataclass(frozen=True, slots=True)
class LiveWindow:
    start_seconds: float
    end_seconds: float
    is_live: bool


class PlaybackBackend(ABC):
    @abstractmethod
    def open(self, stream_config: StreamConfig) -> None: ...
    @abstractmethod
    def play(self) -> None: ...
    @abstractmethod
    def pause(self) -> None: ...
    @abstractmethod
    def stop(self) -> None: ...
    @abstractmethod
    def seek(self, seconds: float) -> None: ...
    @abstractmethod
    def get_tracks(self) -> list[dict[str, object]]: ...
    @abstractmethod
    def get_live_window(self) -> LiveWindow | None: ...
    @abstractmethod
    def set_audio_track(self, track_id: str) -> None: ...
    @abstractmethod
    def set_subtitle_track(self, track_id: str | None) -> None: ...
