from __future__ import annotations

import base64
import binascii
import re

_BASE64URL = re.compile(r"^[A-Za-z0-9_+/-]+={0,2}$")


def decode_base64url(value: str) -> bytes:
    if not isinstance(value, str) or not value or not _BASE64URL.fullmatch(value):
        raise ValueError("Valeur Base64URL invalide")
    unpadded = value.rstrip("=")
    padding = "=" * (-len(unpadded) % 4)
    try:
        # b64decode accepte ici à la fois l'alphabet standard +/ et sa variante
        # URL-safe -_, tous deux rencontrés dans les playlists ClearKey.
        return base64.b64decode(unpadded + padding, altchars=b"-_", validate=True)
    except (binascii.Error, ValueError) as exc:
        raise ValueError("Valeur Base64URL invalide") from exc
