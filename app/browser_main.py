from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import tempfile
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.request import Request, urlopen

from app.drm.adapter import ShakaClearKeyAdapter
from app.player.http_proxy import LocalStreamProxy
from app.playlist import M3UParser


class BrowserApp:
    def __init__(self) -> None:
        ui_dir = Path(__file__).parent / "ui"
        self.ui_html = (ui_dir / "tv_app.html").read_bytes()
        self.proxy = LocalStreamProxy((ui_dir / "player_page.html").read_bytes(), (ui_dir / "chrome_player.html").read_bytes())
        self.parser = M3UParser(); self.channels = []
        app = self

        class Handler(BaseHTTPRequestHandler):
            def do_GET(self) -> None:  # noqa: N802
                if self.path == "/" or self.path.startswith("/?"):
                    return self.send_bytes(200, "text/html; charset=utf-8", app.ui_html)
                self.send_bytes(404, "application/json", b'{"error":"Not found"}')

            def do_POST(self) -> None:  # noqa: N802
                try:
                    if self.path == "/api/load-url":
                        body = self.json_body(); url = str(body.get("url", "")).strip()
                        req = Request(url, headers={"User-Agent": app.chrome_ua})
                        with urlopen(req, timeout=25) as response: text = response.read(30*1024*1024).decode("utf-8-sig", errors="replace")
                        return self.load_playlist(text)
                    if self.path == "/api/load-text":
                        return self.load_playlist(str(self.json_body().get("text", "")))
                    if self.path.startswith("/api/play/"):
                        index = int(self.path.rsplit("/", 1)[1]); channel = app.channels[index]
                        app.proxy.headers = dict(channel.stream.headers)
                        keys = ShakaClearKeyAdapter().adapt(channel.stream.clear_key) if channel.stream.clear_key else {}
                        return self.send_json(200, {"url": app.proxy.wrap(channel.stream.url), "clearKeys": keys})
                    self.send_json(404, {"error": "Route inconnue"})
                except Exception as exc:
                    self.send_json(400, {"error": f"{type(exc).__name__}: {exc}"})

            def load_playlist(self, text: str) -> None:
                parsed = app.parser.parse(text); app.channels = parsed.channels
                channels = [{"id": i, "name": c.name, "group": c.group_title or "Sans catégorie", "logo": c.logo} for i,c in enumerate(app.channels)]
                self.send_json(200, {"channels": channels, "warnings": parsed.warnings[:20]})

            def json_body(self) -> dict:
                size = int(self.headers.get("Content-Length", "0")); return json.loads(self.rfile.read(size) or b"{}")

            def send_json(self, status: int, payload: dict) -> None:
                self.send_bytes(status, "application/json; charset=utf-8", json.dumps(payload, ensure_ascii=False).encode())

            def send_bytes(self, status: int, content_type: str, data: bytes) -> None:
                self.send_response(status); self.send_header("Content-Type", content_type); self.send_header("Content-Length", str(len(data))); self.send_header("Cache-Control", "no-store"); self.end_headers(); self.wfile.write(data)

            def log_message(self, *_args) -> None: return

        self.server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.url = f"http://127.0.0.1:{self.server.server_address[1]}/"

    chrome_ua = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/151.0.0.0 Safari/537.36"

    @staticmethod
    def find_chrome() -> str | None:
        candidates = [shutil.which("chrome"), os.path.join(os.environ.get("PROGRAMFILES", ""), "Google", "Chrome", "Application", "chrome.exe"), os.path.join(os.environ.get("PROGRAMFILES(X86)", ""), "Google", "Chrome", "Application", "chrome.exe"), os.path.join(os.environ.get("LOCALAPPDATA", ""), "Google", "Chrome", "Application", "chrome.exe")]
        return next((p for p in candidates if p and os.path.isfile(p)), None)

    def run(self) -> int:
        chrome = self.find_chrome()
        if not chrome:
            print("Google Chrome est introuvable."); return 1
        thread = threading.Thread(target=self.server.serve_forever, daemon=True); thread.start()
        profile = tempfile.mkdtemp(prefix="remysimpson-tv-chrome-")
        process = subprocess.Popen([
            chrome,
            f"--app={self.url}",
            f"--user-data-dir={profile}",
            "--no-first-run",
            "--autoplay-policy=no-user-gesture-required",
        ])
        try:
            process.wait()
        finally:
            self.server.shutdown(); self.server.server_close(); self.proxy.close()
            shutil.rmtree(profile, ignore_errors=True)
        return 0


def main() -> int:
    return BrowserApp().run()


if __name__ == "__main__":
    raise SystemExit(main())
