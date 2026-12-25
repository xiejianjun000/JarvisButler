"""Provider contracts and shared HTTP helpers (standard library only)."""
from __future__ import annotations

import json
import threading
import urllib.error
import urllib.request
from dataclasses import asdict, dataclass, field, replace
from typing import Any, Iterable, Iterator


@dataclass(frozen=True)
class Capabilities:
    text: bool = True
    streaming: bool = False
    vision: bool = False
    tools: bool = False
    audio_input: bool = False
    audio_output: bool = False
    realtime: bool = False

    def to_dict(self) -> dict[str, bool]:
        return asdict(self)


@dataclass
class ModelInfo:
    id: str
    provider: str
    name: str = ""
    capabilities: Capabilities = field(default_factory=Capabilities)

    def to_dict(self) -> dict[str, Any]:
        d = asdict(self)
        d["capabilities"] = self.capabilities.to_dict()
        return d


class ProviderError(RuntimeError):
    """User-facing provider error with the secret redacted."""


def redact(text: str, secrets: tuple[str, ...] = ()) -> str:
    out = str(text or "")
    for s in secrets:
        if s and len(s) >= 6:
            out = out.replace(s, "[REDACTED]")
    return out


def guess_capabilities(model_id: str, base: Capabilities | None = None) -> Capabilities:
    m = (model_id or "").lower()
    cap = base or Capabilities()
    return replace(
        cap,
        streaming=True,
        tools=cap.tools or any(k in m for k in ("gpt-4", "gpt-5", "claude", "gemini-4", "deepseek", "qwen", "glm", "kimi")),
        vision=cap.vision or any(k in m for k in ("vision", "4o", "4.1", "5", "gemini", "claude", "qvq", "vl")),
        audio_input=cap.audio_input or any(k in m for k in ("audio", "realtime", "omni", "4o")),
    )


class Provider:
    id: str = "base"
    label: str = "Base"

    def __init__(self, base_url: str = "", api_key: str = "", model: str = "", timeout: float = 60.0):
        self.base_url = base_url.strip().rstrip("/")
        self.api_key = api_key.strip()
        self.model = model.strip()
        self.timeout = timeout
        self._cancel = threading.Event()

    def cancel(self) -> None:
        self._cancel.set()

    def reset(self) -> None:
        self._cancel.clear()

    def headers(self) -> dict[str, str]:
        h = {"Accept": "application/json", "Content-Type": "application/json"}
        if self.api_key:
            h["Authorization"] = f"Bearer {self.api_key}"
        return h

    def url(self, path: str) -> str:
        return self.base_url + path

    def _request(self, url: str, *, method: str = "GET", body: bytes | None = None,
                 headers: dict[str, str] | None = None, timeout: float | None = None) -> bytes:
        req = urllib.request.Request(url, data=body, headers=headers or self.headers(), method=method)
        try:
            with urllib.request.urlopen(req, timeout=timeout or self.timeout) as resp:
                return resp.read()
        except urllib.error.HTTPError as exc:
            detail = redact(exc.read().decode("utf-8", "replace")[:300], (self.api_key,))
            raise ProviderError(f"HTTP {exc.code}: {detail or exc.reason}") from None
        except Exception as exc:
            raise ProviderError(redact(str(exc), (self.api_key,))) from None

    def _json(self, url: str, *, method: str = "GET", payload: Any = None,
              headers: dict[str, str] | None = None) -> Any:
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8") if payload is not None else None
        raw = self._request(url, method=method, body=body, headers=headers)
        try:
            return json.loads(raw.decode("utf-8"))
        except ValueError:
            raise ProviderError("服务返回的不是有效 JSON") from None

    def _sse(self, url: str, payload: Any) -> Iterator[dict[str, Any]]:
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        req = urllib.request.Request(url, data=body, headers=self.headers(), method="POST")
        try:
            with urllib.request.urlopen(req, timeout=self.timeout) as resp:
                for raw_line in resp:
                    if self._cancel.is_set():
                        return
                    line = raw_line.decode("utf-8", "replace").strip()
                    if not line or line.startswith(":"):
                        continue
                    if line.startswith("data:"):
                        data = line[5:].strip()
                        if data == "[DONE]":
                            return
                        try:
                            yield json.loads(data)
                        except ValueError:
                            continue
        except urllib.error.HTTPError as exc:
            detail = redact(exc.read().decode("utf-8", "replace")[:300], (self.api_key,))
            raise ProviderError(f"HTTP {exc.code}: {detail or exc.reason}") from None
        except Exception as exc:
            raise ProviderError(redact(str(exc), (self.api_key,))) from None

    def health(self) -> dict[str, Any]:
        return {"ok": bool(self.base_url), "detail": "configured" if self.base_url else "missing base URL"}

    def list_models(self) -> list[ModelInfo]:
        return []

    def stream_chat(self, model: str, messages: list[dict[str, Any]], **kwargs: Any) -> Iterator[dict[str, Any]]:
        raise NotImplementedError

    def transcribe(self, data: bytes, filename: str = "audio.webm", model: str = "", language: str = "") -> str:
        return ""

    def synthesize(self, text: str, voice: str = "", model: str = "") -> bytes:
        return b""


def normalize_events(events: Iterable[dict[str, Any]], model: str) -> Iterator[dict[str, Any]]:
    yield {"type": "meta", "model": model}
    for ev in events:
        yield ev
    yield {"type": "done"}
