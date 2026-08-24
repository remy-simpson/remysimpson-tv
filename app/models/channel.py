from __future__ import annotations

from dataclasses import dataclass, field

from .stream_config import StreamConfig


@dataclass(slots=True)
class Channel:
    name: str
    stream: StreamConfig
    tvg_id: str | None = None
    tvg_name: str | None = None
    logo: str | None = None
    group_title: str | None = None
    channel_number: str | None = None
    attributes: dict[str, str] = field(default_factory=dict)
    warnings: list[str] = field(default_factory=list)
