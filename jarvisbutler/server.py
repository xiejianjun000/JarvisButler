"""Local HTTP server with SSE streaming and a zero-dependency web UI."""
from __future__ import annotations

import json
import mimetypes
import threading
import urllib.parse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any

from . import __version__, config, credentials, providers
from .core.doctor import run as run_doctor
from .core.plugins import PluginHub
from .core.router import Router
from .core.session import Store
from .voice import stt, tts

WEB_DIR = Path(__file__).parent / "web"


def _autodetect_local(cfg: dict[str, Any]) -> None:
    """First-run convenience: connect to a running local Ollama without any API key."""
    if cfg.get("active_provider") or (cfg.get("providers") or []):
        return
    try:
        local = providers.OllamaProvider(timeout=2.0)
        models = local.list_models()
    except Exception:
        return
    if not models:
        return
    preferred = next((m for m in models if "r1" not in m.id.lower() and "think" not in m.id.lower()), models[0])
    item = {"id": "ollama", "label": providers.LABELS["ollama"],
            "base_url": local.base_url, "model": preferred.id}
    config.upsert_provider(cfg, item)
    cfg["active_provider"] = "ollama"
    cfg["active_model"] = preferred.id
    config.save(cfg)


class App:
    def __init__(self, cfg: dict[str, Any] | None = None):
        self.cfg = cfg if cfg is not None else config.load()
        _autodetect_local(self.cfg)
        self.store = Store()
        self.router = Router(self.cfg, self.store)
        self.plugins = PluginHub(self.cfg)

    def state(self) -> dict[str, Any]:
        items = []
        for p in self.cfg.get("providers") or []:
            pid = p.get("id", "")
            items.append({
                "id": pid, "label": p.get("label") or providers.LABELS.get(pid, pid),
                "base_url": p.get("base_url", ""), "model": p.get("model", ""),
                "credential_source": credentials.source(pid),
            })
        return {
            "version": __version__,
            "providers": items,
            "active_provider": self.cfg.get("active_provider", ""),
            "active_model": self.cfg.get("active_model", ""),
            "voice": self.cfg.get("voice", {}),
            "security": self.cfg.get("security", {}),
            "sessions": self.store.list_sessions(),
        }


def _parse_multipart(body: bytes, content_type: str) -> tuple[dict[str, str], tuple[str, bytes] | None]:
    marker = "boundary="
    idx = content_type.find(marker)
    if idx < 0:
        return {}, None
    boundary = content_type[idx + len(marker):].split(";")[0].strip().strip('"').encode("ascii")
    chunks = body.split(b"--" + boundary)
    fields: dict[str, str] = {}
    file_part: tuple[str, bytes] | None = None
    for chunk in chunks:
        if b"\r\n\r\n" not in chunk:
            continue
        head, payload = chunk.split(b"\r\n\r\n", 1)
        payload = payload.rstrip(b"\r\n")
        head_s = head.decode("utf-8", "replace")
        if 'name="file"' in head_s or "filename=" in head_s:
            fn = "audio.webm"
            if "filename=\"" in head_s:
                fn = head_s.split("filename=\"", 1)[1].split("\"", 1)[0]
            file_part = (fn, payload)
        elif 'name="' in head_s:
            key = head_s.split('name="', 1)[1].split('"', 1)[0]
            fields[key] = payload.decode("utf-8", "replace")
    return fields, file_part


class Handler(BaseHTTPRequestHandler):
    app: App

    def log_message(self, fmt: str, *args: Any) -> None:
        # Never print Authorization headers or API keys.
        print(f"[jarvisbutler] {self.address_string()} {fmt % args}")

    def _send(self, status: int, body: bytes, ctype: str = "application/json; charset=utf-8",
              extra: dict[str, str] | None = None) -> None:
        self.send_response(status)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        for k, v in (extra or {}).items():
            self.send_header(k, v)
        self.end_headers()
        try:
            self.wfile.write(body)
        except (BrokenPipeError, ConnectionResetError):
            pass

    def _json(self, status: int, data: Any) -> None:
        self._send(status, json.dumps(data, ensure_ascii=False).encode("utf-8"))

    def _body(self) -> dict[str, Any]:
        length = int(self.headers.get("Content-Length") or 0)
        if length <= 0:
            return {}
        try:
            return json.loads(self.rfile.read(length).decode("utf-8"))
        except ValueError:
            return {}

    def _path(self) -> tuple[str, dict[str, str]]:
        parsed = urllib.parse.urlparse(self.path)
        return parsed.path, {k: v[0] for k, v in urllib.parse.parse_qs(parsed.query).items()}

    def do_GET(self) -> None:
        path, q = self._path()
        app = self.app
        if path in ("/", "/index.html"):
            self._send(200, (WEB_DIR / "index.html").read_bytes(), "text/html; charset=utf-8")
        elif path.startswith("/static/"):
            name = path.removeprefix("/static/")
            if ".." in name or "/" in name:
                self._json(404, {"error": "not found"})
                return
            target = WEB_DIR / name
            if not target.exists():
                self._json(404, {"error": "not found"})
                return
            ctype = mimetypes.guess_type(name)[0] or "application/octet-stream"
            if ctype.startswith("text/") or "javascript" in ctype:
                ctype += "; charset=utf-8"
            self._send(200, target.read_bytes(), ctype)
        elif path == "/health":
            self._json(200, {"status": "ok", "version": __version__})
        elif path == "/api/state":
            self._json(200, app.state())
        elif path == "/api/models":
            self._json(200, app.router.models(q.get("provider", "")))
        elif path == "/api/sessions":
            self._json(200, {"sessions": app.store.list_sessions()})
        elif path == "/api/messages":
            sid = q.get("session", "")
            self._json(200, {"messages": app.store.messages(sid) if sid else []})
        elif path == "/api/doctor":
            self._json(200, run_doctor(app.cfg))
        elif path == "/api/plugins":
            self._json(200, {"plugins": app.plugins.list()})
        else:
            self._json(404, {"error": "not found"})

    def do_POST(self) -> None:
        path, q = self._path()
        app = self.app
        # /api/stt consumes the raw multipart body itself; reading JSON first would block.
        data = {} if path == "/api/stt" else self._body()

        if path == "/api/providers":
            pid = str(data.get("id") or "").strip()
            if pid not in providers.PROVIDERS:
                self._json(400, {"ok": False, "error": f"不支持的供应商类型：{pid}"})
                return
            item = {"id": pid,
                    "label": str(data.get("label") or providers.LABELS[pid]),
                    "base_url": str(data.get("base_url") or "").strip(),
                    "model": str(data.get("model") or "").strip()}
            if item["base_url"] and not item["base_url"].startswith(("http://", "https://")):
                self._json(400, {"ok": False, "error": "Base URL 必须以 http:// 或 https:// 开头"})
                return
            config.upsert_provider(app.cfg, item)
            config.save(app.cfg)
            self._json(200, {"ok": True, "provider": item})
        elif path == "/api/credentials":
            pid = str(data.get("provider") or "").strip()
            key = str(data.get("api_key") or "").strip()
            if pid not in providers.PROVIDERS:
                self._json(400, {"ok": False, "error": "未知供应商"})
                return
            if not key or key.startswith("•"):
                self._json(400, {"ok": False, "error": "密钥不能为空"})
                return
            where = credentials.set_key(pid, key)
            self._json(200, {"ok": True, "stored_in": where, "provider": pid})
        elif path == "/api/voice":
            v = self.app.cfg.setdefault("voice", {})
            for key in ("language", "mode", "stt", "tts", "voice"):
                if key in data:
                    v[key] = str(data[key]).strip()
            config.save(self.app.cfg)
            self._json(200, {"ok": True, "voice": v})
        elif path == "/api/select":
            try:
                out = app.router.select(str(data.get("provider") or ""),
                                        str(data.get("model") or ""),
                                        str(data.get("session") or ""))
                self._json(200, {"ok": True, **out})
            except Exception as exc:
                self._json(400, {"ok": False, "error": str(exc)})
        elif path == "/api/sessions":
            self._json(200, {"ok": True, "session": app.store.create_session()})
        elif path == "/api/cancel":
            sid = str(data.get("session") or "")
            self._json(200, {"ok": app.store.cancel(sid)})
        elif path == "/api/chat":
            sid = str(data.get("session") or "")
            text = str(data.get("text") or "").strip()
            if not sid or not text:
                self._json(400, {"error": "需要 session 与 text"})
                return
            self.send_response(200)
            self.send_header("Content-Type", "text/event-stream; charset=utf-8")
            self.send_header("Cache-Control", "no-cache")
            self.send_header("X-Accel-Buffering", "no")
            self.end_headers()
            try:
                for ev in app.router.stream(sid, text, str(data.get("provider") or ""),
                                            str(data.get("model") or "")):
                    chunk = ("data: " + json.dumps(ev, ensure_ascii=False) + "\n\n").encode("utf-8")
                    self.wfile.write(chunk)
                    self.wfile.flush()
            except (BrokenPipeError, ConnectionResetError):
                app.store.cancel(sid)
        elif path == "/api/stt":
            length = int(self.headers.get("Content-Length") or 0)
            raw = self.rfile.read(length)
            fields, file_part = _parse_multipart(raw, self.headers.get("Content-Type", ""))
            if not file_part:
                self._json(400, {"ok": False, "error": "缺少音频文件"})
                return
            fn, audio = file_part
            result = stt.transcribe(app.router, audio, fn,
                                    fields.get("language") or app.cfg.get("voice", {}).get("language", "zh-CN"),
                                    fields.get("provider", ""))
            self._json(200 if result.get("ok") else 400, result)
        elif path == "/api/tts":
            result = tts.synthesize(app.router, str(data.get("text") or ""),
                                    str(data.get("voice") or ""))
            if result.get("audio"):
                self._send(200, result["audio"], result["content_type"])
            else:
                self._json(200, {"ok": False, "fallback": "browser"})
        elif path == "/api/plugins/execute":
            out = app.plugins.execute(str(data.get("name") or ""), dict(data.get("args") or {}),
                                      bool(data.get("confirmed")))
            self._json(200 if out.get("ok") else 400, out)
        else:
            self._json(404, {"error": "not found"})

    def do_DELETE(self) -> None:
        path, q = self._path()
        if path == "/api/providers":
            pid = q.get("id", "")
            self.app.cfg["providers"] = [p for p in self.app.cfg.get("providers") or [] if p.get("id") != pid]
            config.save(self.app.cfg)
            credentials.delete(pid)
            self._json(200, {"ok": True})
        elif path == "/api/sessions":
            self._json(200, {"ok": self.app.store.delete_session(q.get("id", ""))})
        else:
            self._json(404, {"error": "not found"})


def serve(host: str = "127.0.0.1", port: int = 8765, cfg: dict[str, Any] | None = None) -> None:
    Handler.app = App(cfg)
    server = ThreadingHTTPServer((host, port), Handler)
    print(f"JarvisButler running at http://{host}:{port}")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
