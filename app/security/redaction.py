from __future__ import annotations

import re
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

_SENSITIVE = {"username", "user", "password", "pass", "token", "key", "authorization", "license_key"}


def redact_url(url: str) -> str:
    try:
        pipe = ""
        if "|" in url:
            url, pipe = url.split("|", 1)
        parts = urlsplit(url)
        query = urlencode([(k, "***" if k.lower() in _SENSITIVE else v) for k, v in parse_qsl(parts.query, keep_blank_values=True)])
        host = parts.hostname or ""
        if parts.port:
            host += f":{parts.port}"
        netloc = (("***@" if parts.username is not None else "") + host) if parts.netloc else ""
        result = urlunsplit((parts.scheme, netloc, parts.path, query, parts.fragment))
        if pipe:
            safe_options = []
            for key, value in parse_qsl(pipe, keep_blank_values=True):
                safe_options.append((key, "***" if key.lower() in _SENSITIVE or key.lower() == "drmlicense" else value))
            result += "|" + urlencode(safe_options)
        return result
    except ValueError:
        return "URL invalide"


def redact_text(text: str) -> str:
    text = re.sub(r"(?i)(license_key|authorization|token|password|key)\s*=\s*[^\s&]+", r"\1=***", text)
    return re.sub(r"https?://[^\s]+", lambda m: redact_url(m.group(0)), text)
