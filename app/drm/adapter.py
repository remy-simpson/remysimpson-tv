from __future__ import annotations

from abc import ABC, abstractmethod

from app.models.drm import ClearKeyConfig


class DrmBackendAdapter(ABC):
    @abstractmethod
    def adapt(self, config: ClearKeyConfig) -> object: ...


class ShakaClearKeyAdapter(DrmBackendAdapter):
    """Produit la map drm.clearKeys attendue par Shaka Player."""

    def adapt(self, config: ClearKeyConfig) -> dict[str, str]:
        return {entry.kid.hex(): entry.key.hex() for entry in config.keys}
