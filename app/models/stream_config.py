from __future__ import annotations

from dataclasses import dataclass, field
from enum import StrEnum

from .drm import ClearKeyConfig


class ManifestType(StrEnum):
    AUTO = "auto"
    HLS = "hls"
    DASH = "dash"


@dataclass(slots=True)
class StreamConfig:
    url: str
    manifest_type: ManifestType = ManifestType.AUTO
    headers: dict[str, str] = field(default_factory=dict)
    clear_key: ClearKeyConfig | None = None
    kodi_properties: dict[str, str] = field(default_factory=dict)

    @property
    def user_agent(self) -> str | None:
        return self.headers.get("User-Agent")
