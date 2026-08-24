from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class ClearKeyEntry:
    kid: bytes
    key: bytes

    def __post_init__(self) -> None:
        if len(self.kid) != 16:
            raise ValueError("Un KID ClearKey doit contenir 16 octets")
        if len(self.key) != 16:
            raise ValueError("Une clé ClearKey doit contenir 16 octets")


@dataclass(frozen=True, slots=True)
class ClearKeyConfig:
    keys: tuple[ClearKeyEntry, ...]
    source_format: str

    def __post_init__(self) -> None:
        if not self.keys:
            raise ValueError("La configuration ClearKey ne contient aucune clé")
        if len({entry.kid for entry in self.keys}) != len(self.keys):
            raise ValueError("La configuration contient des KID en double")
