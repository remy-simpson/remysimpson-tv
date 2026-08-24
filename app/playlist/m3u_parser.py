from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from urllib.parse import parse_qsl

from app.drm import ClearKeyParseError, ClearKeyParser
from app.models import Channel, ManifestType, StreamConfig

_ATTR = re.compile(r'''([\w-]+)\s*=\s*(?:"([^"]*)"|'([^']*)'|([^\s,]+))''')


@dataclass(slots=True)
class PlaylistParseResult:
    channels: list[Channel] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)


class M3UParser:
    def __init__(self) -> None:
        self.clear_key_parser = ClearKeyParser()

    def parse(self, text: str) -> PlaylistParseResult:
        result = PlaylistParseResult()
        if not isinstance(text, str) or not text.strip():
            result.warnings.append("Playlist vide")
            return result
        lines = text.lstrip("\ufeff").splitlines()
        if not any(line.strip().upper().startswith("#EXTM3U") for line in lines[:3]):
            result.warnings.append("En-tête #EXTM3U absent")

        pending: dict[str, object] | None = None
        for line_number, raw in enumerate(lines, 1):
            line = raw.strip()
            if not line:
                continue
            if line.upper().startswith("#EXTINF:"):
                if pending is not None:
                    result.warnings.append(f"Ligne {line_number}: entrée précédente sans URL")
                pending = self._parse_extinf(line)
                continue
            if pending is None:
                continue
            if line.upper().startswith("#KODIPROP:"):
                self._add_property(pending, line[len("#KODIPROP:"):])
            elif line.upper().startswith("#EXTVLCOPT:"):
                self._add_vlc_option(pending, line[len("#EXTVLCOPT:"):])
            elif line.upper().startswith("#EXTHTTP:"):
                self._add_ext_http(pending, line[len("#EXTHTTP:"):], result, line_number)
            elif not line.startswith("#"):
                result.channels.append(self._build_channel(pending, line))
                pending = None
        if pending is not None:
            result.warnings.append("Dernière entrée sans URL")
        return result

    def parse_entry(self, text: str) -> Channel | None:
        wrapped = text if "#EXTM3U" in text.upper() else "#EXTM3U\n" + text
        parsed = self.parse(wrapped)
        return parsed.channels[0] if parsed.channels else None

    @staticmethod
    def _parse_extinf(line: str) -> dict[str, object]:
        body = line.split(":", 1)[1]
        metadata, comma, name = body.partition(",")
        attrs = {m.group(1).lower(): next(v for v in m.groups()[1:] if v is not None) for m in _ATTR.finditer(metadata)}
        return {"name": name.strip() if comma else attrs.get("tvg-name", "Chaîne sans nom"), "attrs": attrs,
                "properties": {}, "headers": {}, "warnings": []}

    @staticmethod
    def _add_property(pending: dict[str, object], value: str) -> None:
        key, sep, val = value.partition("=")
        if sep:
            pending["properties"][key.strip()] = val.strip()  # type: ignore[index]

    @staticmethod
    def _add_vlc_option(pending: dict[str, object], value: str) -> None:
        key, sep, val = value.partition("=")
        if not sep:
            return
        mapping = {"http-user-agent": "User-Agent", "http-referrer": "Referer", "http-referer": "Referer", "http-origin": "Origin"}
        header = mapping.get(key.strip().lower())
        if header:
            pending["headers"][header] = val.strip()  # type: ignore[index]

    @staticmethod
    def _add_ext_http(pending: dict[str, object], value: str, result: PlaylistParseResult, line: int) -> None:
        try:
            headers = json.loads(value)
            if not isinstance(headers, dict) or not all(isinstance(k, str) and isinstance(v, str) for k, v in headers.items()):
                raise ValueError
            pending["headers"].update(headers)  # type: ignore[index]
        except (json.JSONDecodeError, ValueError):
            result.warnings.append(f"Ligne {line}: #EXTHTTP invalide")

    def _build_channel(self, pending: dict[str, object], url: str) -> Channel:
        attrs: dict[str, str] = pending["attrs"]  # type: ignore[assignment]
        props: dict[str, str] = pending["properties"]  # type: ignore[assignment]
        headers: dict[str, str] = pending["headers"]  # type: ignore[assignment]
        warnings: list[str] = pending["warnings"]  # type: ignore[assignment]
        url, pipe_options = self._split_pipe_options(url)
        stream_headers = props.get("inputstream.adaptive.stream_headers")
        if stream_headers:
            for key, value in parse_qsl(stream_headers, keep_blank_values=True):
                if key and key not in headers:
                    headers[key] = value
        manifest_raw = props.get("inputstream.adaptive.manifest_type", "").lower()
        manifest = ManifestType.DASH if manifest_raw == "mpd" or url.lower().split("?", 1)[0].endswith(".mpd") else (
            ManifestType.HLS if manifest_raw in {"hls", "m3u8"} or url.lower().split("?", 1)[0].endswith(".m3u8") else ManifestType.AUTO)
        clear_key = None
        license_key = props.get("inputstream.adaptive.license_key")
        if license_key:
            try:
                clear_key = self.clear_key_parser.parse(license_key)
            except ClearKeyParseError as exc:
                warnings.append(f"ClearKey: {exc}")
        if clear_key is None and pipe_options.get("drmlicense"):
            try:
                pairs = {}
                for pair in pipe_options["drmlicense"].split(","):
                    kid, separator, key = pair.partition(":")
                    if not separator:
                        raise ValueError("paire KID:KEY incorrecte")
                    pairs[kid.strip()] = key.strip()
                clear_key = self.clear_key_parser.parse(json.dumps(pairs))
            except (ClearKeyParseError, ValueError) as exc:
                warnings.append(f"ClearKey URL: {exc}")
        # Certains plugins utilisent aussi drmLicense comme header HTTP attendu
        # par le CDN, en plus de s'en servir pour configurer le lecteur.
        if pipe_options.get("drmlicense"):
            headers["drmlicense"] = pipe_options["drmlicense"]
        for option, header in (("user-agent", "User-Agent"), ("referer", "Referer"), ("referrer", "Referer"), ("origin", "Origin")):
            if option in pipe_options and header not in headers:
                headers[header] = pipe_options[option]
        return Channel(
            name=str(pending["name"]), stream=StreamConfig(url, manifest, headers, clear_key, props),
            tvg_id=attrs.get("tvg-id"), tvg_name=attrs.get("tvg-name"), logo=attrs.get("tvg-logo"),
            group_title=attrs.get("group-title"), channel_number=attrs.get("tvg-chno") or attrs.get("channel-number"),
            attributes=attrs, warnings=warnings,
        )

    @staticmethod
    def _split_pipe_options(url: str) -> tuple[str, dict[str, str]]:
        if "|" not in url:
            return url, {}
        clean_url, raw_options = url.split("|", 1)
        options = {key.strip().lower(): value for key, value in parse_qsl(raw_options, keep_blank_values=True)}
        return clean_url.strip(), options
