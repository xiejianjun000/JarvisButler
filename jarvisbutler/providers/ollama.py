"""Ollama local provider."""
from __future__ import annotations

import json
from typing import Any, Iterator

from .base import ModelInfo, Provider, ProviderError, guess_capabilities


class OllamaProvider(Provider):
    id = "ollama"
    label = "Ollama (Local)"

    def __init__(self, base_url: str = "http://127.0.0.1:11434", api_key: str = "", model: str = "", timeout: float = 120.0):
        super().__init__(base_url or "http://127.0.0.1:11434", api_key, model, timeout)
        self.base_url = self.base_url.removesuffix("/v1")

    def health(self) -> dict[str, Any]:
        try:
            self._json(self.url("/api/tags"), headers={"Content-Type": "application/json"})
            return {"ok": True, "detail": "本地 Ollama 已连接"}
        except ProviderError as exc:
            return {"ok": False, "detail": str(exc)}

    def list_models(self) -> list[ModelInfo]:
        try:
            data = self._json(self.url("/api/tags"), headers={"Content-Type": "application/json"})
        except ProviderError:
            return []
        return [ModelInfo(id=str(m.get("name")), provider=self.id, name=str(m.get("name")),
                          capabilities=guess_capabilities(str(m.get("name"))))
                for m in (data.get("models") or []) if m.get("name")]

    def stream_chat(self, model: str, messages: list[dict[str, Any]], **kwargs: Any) -> Iterator[dict[str, Any]]:
        payload = {"model": model or self.model, "messages": messages, "stream": True}
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        req = __import__("urllib.request", fromlist=["Request"]).Request(
            self.url("/api/chat"), data=body, headers={"Content-Type": "application/json"}, method="POST")
        try:
            with __import__("urllib.request").urlopen(req, timeout=self.timeout) as resp:
                for raw_line in resp:
                    if self._cancel.is_set():
                        return
                    line = raw_line.decode("utf-8", "replace").strip()
                    if not line:
                        continue
                    ev = json.loads(line)
                    msg = ev.get("message") or {}
                    if msg.get("content"):
                        yield {"type": "delta", "text": msg["content"]}
                    if ev.get("error"):
                        yield {"type": "error", "message": str(ev["error"])}
                        return
        except Exception as exc:
            yield {"type": "error", "message": str(exc)}
