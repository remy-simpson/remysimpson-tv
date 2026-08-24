from __future__ import annotations

from typing import Any

from app.models.drm import ClearKeyConfig, ClearKeyEntry
from .base64url import decode_base64url


class ClearKeyJwkParser:
    def parse(self, payload: Any) -> ClearKeyConfig:
        if not isinstance(payload, dict) or not isinstance(payload.get("keys"), list):
            raise ValueError("Le JWK doit contenir keys[]")
        if not payload["keys"]:
            raise ValueError("Le JWK ne contient aucune clé")
        entries: list[ClearKeyEntry] = []
        for item in payload["keys"]:
            if not isinstance(item, dict):
                raise ValueError("Entrée JWK invalide")
            if item.get("kty") != "oct":
                raise ValueError("Seules les clés JWK kty=oct sont acceptées")
            if "kid" not in item:
                raise ValueError("KID JWK manquant")
            if "k" not in item:
                raise ValueError("KEY JWK manquante")
            entries.append(ClearKeyEntry(decode_base64url(item["kid"]), decode_base64url(item["k"])))
        return ClearKeyConfig(tuple(entries), "JWK")
