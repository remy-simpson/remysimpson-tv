from __future__ import annotations

import json
import os
import shutil
import subprocess
from pathlib import Path
from urllib.request import Request, urlopen

from PySide6.QtCore import QObject, Qt, QThread, QTimer, QUrl, Signal, Slot
from PySide6.QtGui import QAction, QKeySequence
from PySide6.QtWebChannel import QWebChannel
from PySide6.QtWebEngineCore import QWebEngineProfile, QWebEngineSettings, QWebEngineUrlRequestInterceptor
from PySide6.QtWebEngineWidgets import QWebEngineView
from PySide6.QtWidgets import (
    QFileDialog, QInputDialog, QLabel, QListWidget, QMainWindow, QMessageBox,
    QPlainTextEdit, QPushButton, QSplitter, QToolBar, QVBoxLayout, QWidget,
)

from app.drm.adapter import ShakaClearKeyAdapter
from app.models import Channel
from app.player.http_proxy import LocalStreamProxy
from app.playlist import M3UParser
from app.security import redact_url


class HeaderInterceptor(QWebEngineUrlRequestInterceptor):
    def __init__(self) -> None:
        super().__init__()
        self.headers: dict[str, str] = {}

    def interceptRequest(self, info) -> None:  # noqa: N802 - API Qt
        host = info.requestUrl().host().lower()
        if host in {"cdn.jsdelivr.net"}:
            return
        for key, value in self.headers.items():
            info.setHttpHeader(key.encode(), value.encode())


class Bridge(QObject):
    page_ready = Signal()
    player_event = Signal(dict)

    @Slot()
    def ready(self) -> None:
        self.page_ready.emit()

    @Slot(str)
    def event(self, raw: str) -> None:
        try:
            self.player_event.emit(json.loads(raw))
        except json.JSONDecodeError:
            self.player_event.emit({"kind": "error", "message": "Événement lecteur invalide"})


class UrlLoader(QThread):
    loaded = Signal(str)
    failed = Signal(str)

    def __init__(self, url: str) -> None:
        super().__init__(); self.url = url

    def run(self) -> None:
        try:
            req = Request(self.url, headers={"User-Agent": "remysimpson-TV-PC-Test/0.2"})
            with urlopen(req, timeout=20) as response:
                self.loaded.emit(response.read(30 * 1024 * 1024).decode("utf-8-sig", errors="replace"))
        except Exception as exc:
            self.failed.emit(str(exc))


class MainWindow(QMainWindow):
    def __init__(self) -> None:
        super().__init__()
        self.setWindowTitle("remysimpson TV — Simple Player")
        self.resize(1400, 850)
        self.parser = M3UParser(); self.channels: list[Channel] = []; self.filtered: list[Channel] = []
        self.loader: UrlLoader | None = None; self.pending: Channel | None = None; self.web_ready = False
        self.chrome_launched_for_channel = False

        self.interceptor = HeaderInterceptor()
        QWebEngineProfile.defaultProfile().setUrlRequestInterceptor(self.interceptor)
        self.web = QWebEngineView(); self.bridge = Bridge(); self.channel = QWebChannel()
        self.web.settings().setAttribute(QWebEngineSettings.WebAttribute.LocalContentCanAccessRemoteUrls, True)
        self.web.settings().setAttribute(QWebEngineSettings.WebAttribute.PlaybackRequiresUserGesture, False)
        self.channel.registerObject("bridge", self.bridge); self.web.page().setWebChannel(self.channel)
        self.bridge.page_ready.connect(self._page_ready); self.bridge.player_event.connect(self._player_event)
        html = Path(__file__).with_name("player_page.html").read_bytes()
        chrome_html = Path(__file__).with_name("chrome_player.html").read_bytes()
        self.proxy = LocalStreamProxy(html, chrome_html)
        self.proxy_timer = QTimer(self); self.proxy_timer.setInterval(200)
        self.proxy_timer.timeout.connect(self._drain_proxy_logs); self.proxy_timer.start()
        self.web.load(QUrl(self.proxy.player_url))

        self.categories = QListWidget(); self.categories.setMinimumWidth(180)
        self.channel_list = QListWidget(); self.channel_list.setMinimumWidth(260)
        self.logs = QPlainTextEdit(); self.logs.setReadOnly(True); self.logs.setMaximumBlockCount(1000)
        self.categories.currentTextChanged.connect(self._filter); self.channel_list.itemDoubleClicked.connect(lambda _: self._play_selected())

        controls = QWidget(); layout = QVBoxLayout(controls); layout.setContentsMargins(0, 0, 0, 0)
        play = QPushButton("▶ Lire la chaîne sélectionnée"); play.clicked.connect(self._play_selected)
        layout.addWidget(play); layout.addWidget(QLabel("Chaînes")); layout.addWidget(self.channel_list)
        top = QSplitter(); top.addWidget(self.categories); top.addWidget(controls); top.addWidget(self.web); top.setStretchFactor(2, 1)
        whole = QSplitter(Qt.Orientation.Vertical); whole.addWidget(top); whole.addWidget(self.logs); whole.setStretchFactor(0, 5); whole.setStretchFactor(1, 1)
        self.setCentralWidget(whole); self._toolbar()

    def _toolbar(self) -> None:
        bar = QToolBar(); self.addToolBar(bar)
        for label, handler in (("Ouvrir M3U", self._open_file), ("Charger URL", self._open_url), ("Tester entrée M3U", self._test_entry)):
            action = QAction(label, self); action.triggered.connect(handler); bar.addAction(action)
        fs = QAction("Plein écran (F11)", self); fs.setShortcut(QKeySequence("F11")); fs.triggered.connect(self._toggle_fullscreen); self.addAction(fs); bar.addAction(fs)
        chrome = QAction("Lire dans Chrome", self); chrome.triggered.connect(self._launch_chrome); bar.addAction(chrome)
        esc = QAction(self); esc.setShortcut(QKeySequence("Escape")); esc.triggered.connect(lambda: self.showNormal() if self.isFullScreen() else None); self.addAction(esc)

    def _open_file(self) -> None:
        path, _ = QFileDialog.getOpenFileName(self, "Ouvrir une playlist", "", "Playlists (*.m3u *.m3u8);;Tous (*.*)")
        if path:
            try: self._load_playlist(Path(path).read_text(encoding="utf-8-sig", errors="replace"), path)
            except OSError as exc: QMessageBox.critical(self, "Erreur", str(exc))

    def _open_url(self) -> None:
        url, ok = QInputDialog.getText(self, "Playlist distante", "URL M3U/M3U8 :")
        if not ok or not url.strip(): return
        self._log("HTTP", f"Téléchargement {redact_url(url.strip())}")
        self.loader = UrlLoader(url.strip()); self.loader.loaded.connect(lambda text: self._load_playlist(text, url)); self.loader.failed.connect(self._load_error); self.loader.start()

    def _test_entry(self) -> None:
        text, ok = QInputDialog.getMultiLineText(self, "Tester une entrée M3U", "Colle EXTINF/KODIPROP/EXTVLCOPT/URL :")
        if not ok: return
        channel = self.parser.parse_entry(text)
        if channel is None: QMessageBox.warning(self, "Entrée invalide", "Aucune URL de chaîne trouvée."); return
        self.channels = [channel]; self._refresh(); self.channel_list.setCurrentRow(0); self._play(channel)

    def _load_error(self, error: str) -> None:
        self._log("ERREUR", error); QMessageBox.critical(self, "Téléchargement impossible", error)

    def _load_playlist(self, text: str, source: str) -> None:
        parsed = self.parser.parse(text); self.channels = parsed.channels; self._refresh()
        self._log("M3U", f"{len(self.channels)} chaînes chargées depuis {redact_url(source)}")
        for warning in parsed.warnings[:20]: self._log("M3U", warning)
        if not self.channels: QMessageBox.warning(self, "Playlist", "Aucune chaîne valide trouvée.")

    def _refresh(self) -> None:
        groups = sorted({c.group_title or "Sans catégorie" for c in self.channels}, key=str.casefold)
        self.categories.clear(); self.categories.addItem("Toutes les chaînes"); self.categories.addItems(groups); self.categories.setCurrentRow(0)

    def _filter(self, group: str) -> None:
        self.filtered = self.channels if group == "Toutes les chaînes" else [c for c in self.channels if (c.group_title or "Sans catégorie") == group]
        self.channel_list.clear(); self.channel_list.addItems([c.name for c in self.filtered])

    def _play_selected(self) -> None:
        row = self.channel_list.currentRow()
        if 0 <= row < len(self.filtered): self._play(self.filtered[row])

    def _play(self, channel: Channel) -> None:
        self.chrome_launched_for_channel = False
        if channel.stream.clear_key is None and any("ClearKey" in w for w in channel.warnings):
            QMessageBox.critical(self, "ClearKey invalide", "La clé n'a pas pu être parsée. Consulte les logs.")
            for warning in channel.warnings: self._log("DRM", warning)
            return
        self.pending = channel
        self.proxy.headers = dict(channel.stream.headers)
        keys = ShakaClearKeyAdapter().adapt(channel.stream.clear_key) if channel.stream.clear_key else {}
        safe = {"url": self.proxy.wrap(channel.stream.url), "clearKeys": keys}
        self.current_player_config = safe
        self._log("PLAYER", f"Ouverture {channel.name} — {redact_url(channel.stream.url)}")
        self._log("DRM", f"ClearKey : {len(keys)} clé(s)" if keys else "Aucun DRM configuré")
        if self.web_ready: self.web.page().runJavaScript("openStream(" + json.dumps(safe) + ")")

    def _page_ready(self) -> None:
        self.web_ready = True; self._log("PLAYER", "Moteur Shaka prêt")
        if self.pending: self._play(self.pending)

    def _player_event(self, event: dict) -> None:
        if event.get("kind") == "error":
            message = str(event.get("message", "Erreur lecteur"))
            if event.get("name"): message += f" — {event['name']} ({event.get('code', '?')})"
            if event.get("category") is not None: message += f" — catégorie {event['category']}"
            if event.get("severity") is not None: message += f" — sévérité {event['severity']}"
            if event.get("httpStatus") is not None: message += f" — HTTP {event['httpStatus']}"
            if event.get("requestType") is not None: message += f" — requête {event['requestType']}"
            self._log("ERREUR", message)
            if event.get("code") in {4032, 6001} and not self.chrome_launched_for_channel:
                self._log("PLAYER", "Backend Qt incompatible, ouverture automatique dans Google Chrome")
                self._launch_chrome()
        elif event.get("kind") == "loaded":
            tracks = event.get("tracks", []); live = event.get("live", False)
            self._log("PLAYER", f"Lecture chargée — live={live} — {len(tracks)} piste(s)")
            if live: self._log("LIVE", f"Fenêtre {event.get('start', 0):.0f}s → {event.get('end', 0):.0f}s")

    def _toggle_fullscreen(self) -> None:
        self.showNormal() if self.isFullScreen() else self.showFullScreen()

    def _launch_chrome(self) -> None:
        config = getattr(self, "current_player_config", None)
        if not config:
            self._log("CHROME", "Sélectionne d'abord une chaîne")
            return
        candidates = [
            shutil.which("chrome"),
            os.path.join(os.environ.get("PROGRAMFILES", ""), "Google", "Chrome", "Application", "chrome.exe"),
            os.path.join(os.environ.get("PROGRAMFILES(X86)", ""), "Google", "Chrome", "Application", "chrome.exe"),
            os.path.join(os.environ.get("LOCALAPPDATA", ""), "Google", "Chrome", "Application", "chrome.exe"),
        ]
        chrome = next((path for path in candidates if path and os.path.isfile(path)), None)
        if not chrome:
            self._log("CHROME", "Google Chrome est introuvable")
            QMessageBox.warning(self, "Chrome introuvable", "Installe Google Chrome ou vérifie son emplacement.")
            return
        url = self.proxy.create_chrome_session(config)
        subprocess.Popen([chrome, f"--app={url}", "--autoplay-policy=no-user-gesture-required"])
        self.chrome_launched_for_channel = True
        self._log("CHROME", "Lecteur ouvert dans Google Chrome")

    def _log(self, area: str, message: str) -> None:
        self.logs.appendPlainText(f"[{area}] {message}")

    def _drain_proxy_logs(self) -> None:
        for message in self.proxy.drain_logs():
            self._log("PROXY", message)

    def closeEvent(self, event) -> None:  # noqa: N802 - API Qt
        self.proxy.close()
        super().closeEvent(event)
