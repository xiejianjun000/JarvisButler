"""End-to-end tests using only the standard library."""
from __future__ import annotations

import json
import os
import re
import subprocess
import sys
import tempfile
import threading
import unittest
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from jarvisbutler import config, credentials  # noqa: E402
from jarvisbutler.core.plugins import Plugin, PluginHub  # noqa: E402
from jarvisbutler.core.router import Router  # noqa: E402
from jarvisbutler.core.session import Store  # noqa: E402
from jarvisbutler.server import App, Handler, serve  # noqa: E402


class FakeModelServer(BaseHTTPRequestHandler):
    def log_message(self, fmt, *args):
        pass

    def _json(self, data):
        b = json.dumps(data, ensure_ascii=False).encode("utf-8")
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(b)))
        self.end_headers()
        self.wfile.write(b)

    def do_GET(self):
        if self.path == "/v1/models":
            self._json({"data": [{"id": "test-model"}, {"id": "test-vision"}]})
        else:
            self.send_error(404)

    def do_POST(self):
        length = int(self.headers.get("Content-Length") or 0)
        body = self.rfile.read(length)
        assert self.headers.get("Authorization") == "Bearer test-secret-key-123456"
        if self.path == "/v1/chat/completions":
            payload = json.loads(body.decode("utf-8"))
            assert payload["stream"] is True
            self.send_response(200)
            self.send_header("Content-Type", "text/event-stream")
            self.end_headers()
            for word in ("你好", "，", "世界"):
                self.wfile.write(("data: " + json.dumps(
                    {"choices": [{"delta": {"content": word}}]}, ensure_ascii=False) + "\n\n").encode("utf-8"))
            self.wfile.write(b"data: [DONE]\n\n")
        elif self.path == "/v1/audio/transcriptions":
            assert b"name=\"file\"" in body
            self._json({"text": "测试编号五二八"})
        elif self.path == "/v1/audio/speech":
            self.send_response(200)
            self.send_header("Content-Type", "audio/mpeg")
            self.end_headers()
            self.wfile.write(b"ID3TESTAUDIO")
        else:
            self.send_error(404)


class JarvisButlerTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.fake = ThreadingHTTPServer(("127.0.0.1", 0), FakeModelServer)
        cls.fake_port = cls.fake.server_address[1]
        threading.Thread(target=cls.fake.serve_forever, daemon=True).start()
        cls.tmp = tempfile.TemporaryDirectory()
        os.environ["JARVISBUTLER_HOME"] = cls.tmp.name
        os.environ["JARVISBUTLER_OPENAI_COMPAT_API_KEY"] = "test-secret-key-123456"
        cls.base = f"http://127.0.0.1:{cls.fake_port}/v1"
        cfg = config.load()
        config.upsert_provider(cfg, {"id": "openai-compat", "label": "OpenAI Compatible",
                                     "base_url": cls.base, "model": "test-model"})
        cfg["active_provider"] = "openai-compat"
        cfg["active_model"] = "test-model"
        config.save(cfg)
        cls.app = App(cfg)
        Handler.app = cls.app
        cls.server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        cls.port = cls.server.server_address[1]
        threading.Thread(target=cls.server.serve_forever, daemon=True).start()

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.fake.shutdown()
        cls.tmp.cleanup()
        os.environ.pop("JARVISBUTLER_HOME", None)
        os.environ.pop("JARVISBUTLER_OPENAI_COMPAT_API_KEY", None)

    def req(self, path, method="GET", payload=None, raw=None, ctype=None):
        data = raw if raw is not None else (json.dumps(payload, ensure_ascii=False).encode() if payload is not None else None)
        headers = {"Content-Type": ctype} if ctype else ({"Content-Type": "application/json"} if data else {})
        r = urllib.request.Request(f"http://127.0.0.1:{self.port}{path}", data=data, headers=headers, method=method)
        with urllib.request.urlopen(r, timeout=10) as resp:
            return resp.status, resp.read(), resp.headers.get("Content-Type", "")

    def test_config_has_no_secret(self):
        text = (Path(self.tmp.name) / "config.json").read_text(encoding="utf-8")
        self.assertNotIn("test-secret-key-123456", text)
        self.assertEqual(credentials.source("openai-compat"), "env:JARVISBUTLER_OPENAI_COMPAT_API_KEY")

    def test_models_and_state(self):
        st, body, _ = self.req("/api/models?provider=openai-compat")
        self.assertEqual(st, 200)
        ids = [m["id"] for m in json.loads(body)["models"]]
        self.assertIn("test-model", ids)
        st, body, _ = self.req("/api/state")
        self.assertEqual(st, 200)
        self.assertEqual(json.loads(body)["active_model"], "test-model")

    def test_chat_sse_and_persistence(self):
        st, body, ctype = self.req("/api/sessions", method="POST")
        sid = json.loads(body)["session"]["id"]
        st, body, ctype = self.req("/api/chat", method="POST", payload={"session": sid, "text": "你好"})
        self.assertEqual(st, 200)
        self.assertIn("text/event-stream", ctype)
        events = [json.loads(line[6:]) for line in body.decode().splitlines() if line.startswith("data: ")]
        answer = "".join(e.get("text", "") for e in events if e.get("type") == "delta")
        self.assertEqual(answer, "你好，世界")
        self.assertTrue(any(e.get("type") == "done" for e in events))
        _, body, _ = self.req("/api/messages?session=" + sid)
        rows = json.loads(body)["messages"]
        self.assertEqual([r["role"] for r in rows], ["user", "assistant"])
        self.assertEqual(rows[1]["content"], "你好，世界")

    def test_stt_and_tts(self):
        boundary = "----jbtest"
        raw = (f"--{boundary}\r\nContent-Disposition: form-data; name=\"language\"\r\n\r\nzh-CN\r\n"
               f"--{boundary}\r\nContent-Disposition: form-data; name=\"file\"; filename=\"a.webm\"\r\n"
               f"Content-Type: audio/webm\r\n\r\nFAKEAUDIO\r\n--{boundary}--\r\n").encode()
        st, body, _ = self.req("/api/stt", method="POST", raw=raw, ctype=f"multipart/form-data; boundary={boundary}")
        self.assertEqual(st, 200)
        self.assertEqual(json.loads(body)["text"], "测试编号五二八")
        st, body, ctype = self.req("/api/tts", method="POST", payload={"text": "你好"})
        self.assertEqual(st, 200)
        self.assertEqual(body, b"ID3TESTAUDIO")

    def test_doctor_and_plugins(self):
        _, body, _ = self.req("/api/doctor")
        d = json.loads(body)
        self.assertTrue(any(c["name"] == "模型连接" and c["ok"] for c in d["checks"]))
        self.assertTrue(any(c["name"] == "离线语音识别" for c in d["checks"]))
        hub = PluginHub(self.app.cfg)
        hub.register(Plugin("echo", "Echo", permissions=["text"], handler=lambda text: text))
        blocked = hub.execute("echo", {"text": "hi"}, confirmed=False)
        self.assertTrue(blocked["needs_confirm"])
        self.assertEqual(hub.execute("echo", {"text": "hi"}, confirmed=True)["result"], "hi")

    def test_offline_asr_when_model_present(self):
        from jarvisbutler.voice import local_asr
        if not local_asr.available():
            self.skipTest("offline ASR model not installed")
        sample = local_asr.model_dir() / "test_wavs" / "0.wav"
        if not sample.exists():
            self.skipTest("offline ASR sample wav not found")
        text = local_asr.transcribe(sample.read_bytes(), sample.name, "zh-CN")
        self.assertTrue(text and any("\u4e00" <= ch <= "\u9fff" for ch in text))

    def test_no_hardcoded_secrets_in_repo(self):
        pattern = re.compile(r"(sk-[A-Za-z0-9_-]{20,}|bce-v3/[A-Za-z0-9]{20,}|AKID[A-Za-z0-9]{20,})")
        files = [p for p in ROOT.rglob("*") if p.is_file() and ".git" not in p.parts and p.suffix != ".pyc"]
        for p in files:
            if p.name == "test_jarvisbutler.py":
                continue
            self.assertIsNone(pattern.search(p.read_text(encoding="utf-8", errors="ignore")), str(p))

    def test_js_syntax(self):
        if not subprocess.run(["node", "--version"], capture_output=True).returncode == 0:
            self.skipTest("node is not available")
        for p in (ROOT / "jarvisbutler" / "web").glob("*.js"):
            r = subprocess.run(["node", "--check", str(p)], capture_output=True, text=True)
            self.assertEqual(r.returncode, 0, r.stderr)


if __name__ == "__main__":
    unittest.main(verbosity=2)
