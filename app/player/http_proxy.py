from __future__ import annotations

import base64
import gzip
import re
import threading
import xml.etree.ElementTree as ET
import zlib
from collections import deque
from secrets import token_urlsafe
from urllib.parse import parse_qs
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import quote, unquote, urljoin, urlsplit
from urllib.request import Request, urlopen

from app.security import redact_text

_HLS_URI = re.compile(r'URI=("|\')([^"\']+)(\1)')
_MPD_URL_ATTRS = {"media", "initialization", "sourceURL", "href", "url"}
_DASH_TEMPLATE = re.compile(r"\$(?!\$)[A-Za-z]+(?:%0\d+d)?\$")


def _encode(value: str) -> str:
    return base64.urlsafe_b64encode(value.encode()).decode().rstrip("=")


def _decode(value: str) -> str:
    return base64.urlsafe_b64decode(value + "=" * (-len(value) % 4)).decode()


class LocalStreamProxy:
    def __init__(self, player_html: bytes, chrome_html: bytes | None = None, on_log=None) -> None:
        self.headers: dict[str, str] = {}
        self.player_html = player_html
        self.chrome_html = chrome_html or player_html
        self.chrome_sessions: dict[str, dict[str, object]] = {}
        self.dash_templates: dict[str, tuple[str, list[str]]] = {}
        self.on_log = on_log or (lambda _message: None)
        self.logs: deque[str] = deque(maxlen=2000)
        proxy = self

        class Handler(BaseHTTPRequestHandler):
            def do_OPTIONS(self) -> None:  # noqa: N802
                self.send_response(204); self._cors(); self.end_headers()

            def do_GET(self) -> None:  # noqa: N802
                if self.path.split("?", 1)[0] == "/player":
                    return self._send(200, "text/html; charset=utf-8", proxy.player_html)
                if self.path.startswith("/chrome/"):
                    token = self.path.split("/chrome/", 1)[1].split("?", 1)[0]
                    config = proxy.chrome_sessions.get(token)
                    if config is None:
                        return self._send(404, "text/plain", b"Session expired")
                    import json
                    payload = json.dumps(config, ensure_ascii=False).replace("</", "<\\/").encode()
                    page = proxy.chrome_html.replace(b"__CONFIG__", payload)
                    return self._send(200, "text/html; charset=utf-8", page)
                if self.path.startswith("/template/"):
                    token_and_query = self.path.split("/template/", 1)[1]
                    token, _, query = token_and_query.partition("?")
                    stored = proxy.dash_templates.get(token)
                    if stored is None:
                        return self._send(404, "text/plain", b"Template expired")
                    template, placeholders = stored
                    values = parse_qs(query, keep_blank_values=True)
                    upstream = template
                    for index, placeholder in enumerate(placeholders):
                        replacement = values.get(f"p{index}", [""])[0]
                        upstream = upstream.replace(placeholder, replacement, 1)
                    return self._fetch_upstream(upstream)
                if not self.path.startswith("/stream/"):
                    return self._send(404, "text/plain", b"Not found")
                try:
                    upstream = _decode(unquote(self.path.split("/stream/", 1)[1].split("?", 1)[0]))
                    return self._fetch_upstream(upstream)
                except Exception as exc:
                    proxy.log(f"Erreur proxy : {type(exc).__name__}: {exc}")
                    self._send(502, "text/plain; charset=utf-8", f"Proxy: {type(exc).__name__}: {exc}".encode())

            def _fetch_upstream(self, upstream: str) -> None:
                try:
                    headers = dict(proxy.headers)
                    headers.setdefault("User-Agent", "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/151.0.0.0 Safari/537.36")
                    headers["Accept-Encoding"] = "identity"
                    for name in ("Range", "If-Range"):
                        value = self.headers.get(name)
                        if value: headers[name] = value
                    request = Request(upstream, headers=headers)
                    with urlopen(request, timeout=30) as response:
                        data = response.read()
                        content_type = response.headers.get("Content-Type", "application/octet-stream")
                        encoding = response.headers.get("Content-Encoding", "").lower().strip()
                        proxy.log(f"HTTP {response.status} — {content_type} — {len(data)} octets — compression={encoding or 'aucune'}")
                        if encoding == "gzip":
                            data = gzip.decompress(data)
                        elif encoding == "deflate":
                            try: data = zlib.decompress(data)
                            except zlib.error: data = zlib.decompress(data, -zlib.MAX_WBITS)
                        final_url = response.geturl()
                        if final_url != upstream:
                            proxy.log("Redirection HTTP suivie avec succès")
                        if self._is_hls(content_type, final_url, data):
                            data = proxy._rewrite_hls(data, final_url)
                        elif self._is_mpd(content_type, final_url, data):
                            data = proxy._rewrite_mpd(data, final_url)
                        self.send_response(response.status)
                        self._cors()
                        for name in ("Content-Type", "Content-Range", "Accept-Ranges", "Cache-Control"):
                            value = response.headers.get(name)
                            if value: self.send_header(name, value)
                        self.send_header("Content-Length", str(len(data))); self.end_headers(); self.wfile.write(data)
                except Exception as exc:
                    proxy.log(f"Erreur proxy : {type(exc).__name__}: {exc}")
                    self._send(502, "text/plain; charset=utf-8", f"Proxy: {type(exc).__name__}: {exc}".encode())

            def _cors(self) -> None:
                self.send_header("Access-Control-Allow-Origin", "*")
                self.send_header("Access-Control-Allow-Headers", "Range, Content-Type, Authorization")
                self.send_header("Access-Control-Expose-Headers", "Content-Length, Content-Range, Accept-Ranges")

            def _send(self, status: int, content_type: str, data: bytes) -> None:
                self.send_response(status); self._cors(); self.send_header("Content-Type", content_type)
                self.send_header("Content-Length", str(len(data))); self.end_headers(); self.wfile.write(data)

            @staticmethod
            def _is_hls(content_type: str, url: str, data: bytes) -> bool:
                return "mpegurl" in content_type.lower() or urlsplit(url).path.lower().endswith(".m3u8") or data.lstrip().startswith(b"#EXTM3U")

            @staticmethod
            def _is_mpd(content_type: str, url: str, data: bytes) -> bool:
                return "dash+xml" in content_type.lower() or urlsplit(url).path.lower().endswith(".mpd") or data.lstrip().startswith((b"<?xml", b"<MPD"))

            def log_message(self, *_args) -> None:
                return

        self.server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.port = self.server.server_address[1]
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()

    @property
    def player_url(self) -> str:
        return f"http://127.0.0.1:{self.port}/player"

    def wrap(self, upstream_url: str) -> str:
        return f"http://127.0.0.1:{self.port}/stream/{_encode(upstream_url)}"

    def create_chrome_session(self, config: dict[str, object]) -> str:
        token = token_urlsafe(24)
        self.chrome_sessions[token] = config
        return f"http://127.0.0.1:{self.port}/chrome/{token}"

    def wrap_template(self, upstream_template: str) -> str:
        placeholders = _DASH_TEMPLATE.findall(upstream_template)
        if not placeholders:
            return self.wrap(upstream_template)
        token = token_urlsafe(18)
        self.dash_templates[token] = (upstream_template, placeholders)
        query = "&".join(f"p{index}={placeholder}" for index, placeholder in enumerate(placeholders))
        return f"http://127.0.0.1:{self.port}/template/{token}?{query}"

    def close(self) -> None:
        self.server.shutdown(); self.server.server_close()

    def log(self, message: str) -> None:
        self.logs.append(message)
        try: self.on_log(message)
        except Exception: pass

    def drain_logs(self) -> list[str]:
        messages: list[str] = []
        while self.logs:
            messages.append(self.logs.popleft())
        return messages

    def _rewrite_hls(self, data: bytes, base_url: str) -> bytes:
        text = data.decode("utf-8-sig", errors="replace")
        output: list[str] = []
        for line in text.splitlines():
            stripped = line.strip()
            if stripped and not stripped.startswith("#"):
                line = self.wrap(urljoin(base_url, stripped))
            elif "URI=" in line:
                line = _HLS_URI.sub(lambda m: f'URI={m.group(1)}{self.wrap(urljoin(base_url, m.group(2)))}{m.group(1)}', line)
            output.append(line)
        return ("\n".join(output) + "\n").encode()

    def _rewrite_mpd(self, data: bytes, base_url: str) -> bytes:
        try:
            root = ET.fromstring(data)
        except ET.ParseError as exc:
            preview = redact_text(data[:180].decode("utf-8", errors="replace").replace("\r", " ").replace("\n", " "))
            self.log(f"MPD invalide reçu : {exc} — aperçu={preview!r}")
            raise ValueError(f"la réponse annoncée comme MPD n'est pas du XML valide ({exc})") from exc
        local_root = root.tag.rsplit("}", 1)[-1]
        if local_root != "MPD":
            self.log(f"XML reçu mais racine incorrecte : {local_root}")
            raise ValueError(f"racine XML {local_root!r} au lieu de 'MPD'")
        self.log("MPD XML valide avant réécriture")
        # Shaka attend une racine littérale <MPD>. ElementTree remplace sinon
        # le namespace DASH par <ns0:MPD>, XML valide mais refusé par Shaka.
        if root.tag.startswith("{"):
            dash_namespace = root.tag[1:].split("}", 1)[0]
            ET.register_namespace("", dash_namespace)
        for prefix, namespace in (
            ("cenc", "urn:mpeg:cenc:2013"),
            ("mspr", "urn:microsoft:playready"),
            ("xlink", "http://www.w3.org/1999/xlink"),
            ("scte35", "urn:scte:scte35:2013:xml"),
        ):
            ET.register_namespace(prefix, namespace)
        rewritten_count = 0
        for element in root.iter():
            local_name = element.tag.rsplit("}", 1)[-1]
            if local_name in {"BaseURL", "Location"} and element.text and element.text.strip():
                element.text = self.wrap(urljoin(base_url, element.text.strip()))
                rewritten_count += 1
            for attr, value in list(element.attrib.items()):
                if attr.rsplit("}", 1)[-1] in _MPD_URL_ATTRS and value and not value.startswith("urn:"):
                    absolute = urljoin(base_url, value)
                    element.attrib[attr] = self.wrap_template(absolute) if "$" in value else self.wrap(absolute)
                    rewritten_count += 1
        output = ET.tostring(root, encoding="utf-8", xml_declaration=True)
        ET.fromstring(output)
        if b"<MPD" not in output[:500]:
            raise ValueError("le namespace DASH n'a pas conservé une racine <MPD>")
        self.log(f"MPD valide après réécriture — {rewritten_count} URL(s) modifiée(s) — {len(output)} octets")
        return output
