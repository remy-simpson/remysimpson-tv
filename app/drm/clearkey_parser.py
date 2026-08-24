from __future__ import annotations

import json

from app.models.drm import ClearKeyConfig
from .clearkey_hex import ClearKeyHexParser
from .clearkey_jwk import ClearKeyJwkParser


class ClearKeyParseError(ValueError):
    """Erreur sûre à afficher : elle ne contient jamais le secret d'entrée."""


class ClearKeyParser:
    def __init__(self) -> None:
        self.hex_parser = ClearKeyHexParser()
        self.jwk_parser = ClearKeyJwkParser()

    def parse(self, license_key: str) -> ClearKeyConfig:
        if not isinstance(license_key, str) or not license_key.strip():
            raise ClearKeyParseError("Configuration ClearKey vide")
        normalized = license_key.strip()
        if normalized.startswith("="):
            normalized = normalized[1:].lstrip()
        try:
            payload = json.loads(normalized)
        except json.JSONDecodeError as exc:
            raise ClearKeyParseError("JSON ClearKey incorrect") from exc
        try:
            if isinstance(payload, dict) and "keys" in payload:
                return self.jwk_parser.parse(payload)
            return self.hex_parser.parse(payload)
        except (TypeError, ValueError) as exc:
            raise ClearKeyParseError(str(exc)) from exc
