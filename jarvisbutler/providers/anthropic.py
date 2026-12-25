"""Anthropic Messages API provider."""
from __future__ import annotations

import json
from typing import Any, Iterator

from .base import ModelInfo, Provider, ProviderError, guess_capabilities


class AnthropicProvider(Provider):
    id = "anthropic"
    label = "Anthropic"

    def headers(self) -> dict[str, str]:
        h = {"Content-Type": "application/json", "anthropic-version": "2023-06-01"}
        if self.api_key:
            h["x-api-key"] = self.api_key
        return h

    def _base(self) -> str:
        return self.base_url or "https://api.anthropic.com/v1"

    def health(self) -> dict[str, Any]:
        if not self.api_key:
            return {"ok": False, "detail": "缺少 API Key"}
        try:
            self._json(self._base() + "/models")
            return {"ok": True, "detail": "已连接"}
        except ProviderError as exc:
            return {"ok": False, "detail": str(exc)}

    def list_models(self) -> list[ModelInfo]:
        try:
            data = self._json(self._base() + "/models")
        except ProviderError:
            return []
        return [ModelInfo(id=str(m.get("id")), provider=self.id, name=str(m.get("display_name") or m.get("id")),
                          capabilities=guess_capabilities(str(m.get("id")), guess_capabilities("claude")))
                for m in (data.get("data") or []) if m.get("id")]

    def stream_chat(self, model: str, messages: list[dict[str, Any]], **kwargs: Any) -> Iterator[dict[str, Any]]:
        system = "\n".join(str(m.get("content") or "") for m in messages if m.get("role") == "system")
        body = [{"role": "model" if m.get("role") == "assistant" else "user",
                 "content": str(m.get("content") or "")}
                for m in messages if m.get("role") != "system"]
        payload: dict[str, Any] = {"model": model or self.model, "max_tokens": 4096, "messages": body, "stream": True}
        if system:
            payload["system"] = system
        for ev in self._sse(self._base() + "/messages", payload):
            if ev.get("type") == "content_block_delta":
                text = (ev.get("delta") or {}).get("text")
                if text:
                    yield {"type": "delta", "text": text}
            elif ev.get("type") == "error":
                yield {"type": "error", "message": str((ev.get("error") or {}).get("message") or ev)}
                return
