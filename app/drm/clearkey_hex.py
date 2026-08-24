from __future__ import annotations

import re
from typing import Any

from app.models.drm import ClearKeyConfig, ClearKeyEntry

_HEX_128 = re.compile(r"^[0-9a-fA-F]{32}$")


class ClearKeyHexParser:
    def parse(self, payload: Any) -> ClearKeyConfig:
        if not isinstance(payload, dict) or not payload:
            raise ValueError("Le format HEX doit être un objet KID:KEY non vide")
        entries: list[ClearKeyEntry] = []
        for kid, key in payload.items():
            if not isinstance(kid, str) or not _HEX_128.fullmatch(kid):
                raise ValueError("KID HEX invalide (32 caractères attendus)")
            if not isinstance(key, str) or not _HEX_128.fullmatch(key):
                raise ValueError("KEY HEX invalide (32 caractères attendus)")
            entries.append(ClearKeyEntry(bytes.fromhex(kid), bytes.fromhex(key)))
        return ClearKeyConfig(tuple(entries), "HEX")
