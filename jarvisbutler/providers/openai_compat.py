"""OpenAI-compatible provider: gateways, aggregators, and local servers."""
from __future__ import annotations

import base64
import json
import mimetypes
import uuid
from typing import Any, Iterator

from .base import ModelInfo, Provider, ProviderError, guess_capabilities


def _multipart(fields: dict[str, str], file_field: str, filename: str, data: bytes) -> tuple[bytes, str]:
    boundary = "----JarvisButler" + uuid.uuid4().hex
    parts: list[bytes] = []
    for k, v in fields.items():
        parts.append(f"--{boundary}\r\nContent-Disposition: form-data; name=\"{k}\"\r\n\r\n{v}\r\n".encode("utf-8"))
    ctype = mimetypes.guess_type(filename)[0] or "application/octet-stream"
    parts.append(
        f"--{boundary}\r\nContent-Disposition: form-data; name=\"{file_field}\"; filename=\"{filename}\"\r\n"
        f"Content-Type: {ctype}\r\n\r\n".encode("utf-8") + data + b"\r\n"
    )
    parts.append(f"--{boundary}--\r\n".encode("utf-8"))
    return b"".join(parts), f"multipart/form-data; boundary={boundary}"


class OpenAICompatibleProvider(Provider):
    id = "openai-compat"
    label = "OpenAI Compatible"

    def health(self) -> dict[str, Any]:
        if not self.base_url:
            return {"ok": False, "detail": "请填写 Base URL"}
        try:
            data = self._json(self.url("/models"))
            ids = [x.get("id") for x in (data.get("data") or []) if isinstance(x, dict) and x.get("id")]
            return {"ok": True, "detail": f"已连接，发现 {len(ids)} 个模型"}
        except ProviderError as exc:
            return {"ok": False, "detail": str(exc)}

    def list_models(self) -> list[ModelInfo]:
        try:
            data = self._json(self.url("/models"))
        except ProviderError:
            return []
        out: list[ModelInfo] = []
        for row in data.get("data") or []:
            mid = str(row.get("id") or "").strip()
            if not mid:
                continue
            out.append(ModelInfo(id=mid, provider=self.id, name=str(row.get("name") or mid),
                                 capabilities=guess_capabilities(mid)))
        return out

    def stream_chat(self, model: str, messages: list[dict[str, Any]], **kwargs: Any) -> Iterator[dict[str, Any]]:
        payload: dict[str, Any] = {
            "model": model or self.model,
            "messages": messages,
            "stream": True,
        }
        if kwargs.get("temperature") is not None:
            payload["temperature"] = kwargs["temperature"]
        for ev in self._sse(self.url("/chat/completions"), payload):
            if self._cancel.is_set():
                return
            choices = ev.get("choices") or []
            if choices:
                delta = (choices[0].get("delta") or {}).get("content")
                if delta:
                    yield {"type": "delta", "text": delta}
            if ev.get("error"):
                yield {"type": "error", "message": str(ev["error"])}
                return

    def transcribe(self, data: bytes, filename: str = "audio.webm", model: str = "", language: str = "") -> str:
        fields = {"model": model or "whisper-1"}
        if language:
            fields["language"] = language
        body, ctype = _multipart(fields, "file", filename, data)
        headers = {k: v for k, v in self.headers().items() if k != "Content-Type"}
        headers["Content-Type"] = ctype
        raw = self._request(self.url("/audio/transcriptions"), method="POST", body=body, headers=headers)
        try:
            return str(json.loads(raw.decode("utf-8")).get("text") or "").strip()
        except ValueError:
            return ""

    def synthesize(self, text: str, voice: str = "", model: str = "") -> bytes:
        payload = {"model": model or "tts-1", "input": text, "voice": voice or "alloy"}
        raw = self._request(self.url("/audio/speech"), method="POST",
                            body=json.dumps(payload, ensure_ascii=False).encode("utf-8"))
        return raw


class GeminiNativeProvider(Provider):
    """Google Gemini native API, also usable through compatible Gemini gateways."""
    id = "gemini"
    label = "Google Gemini"
    auth_header = "x-goog-api-key"

    def headers(self) -> dict[str, str]:
        h = {"Content-Type": "application/json"}
        if self.api_key:
            key = self.auth_header if self.auth_header == "x-goog-api-key" else "Authorization"
            h[key] = self.api_key if key == "x-goog-api-key" else f"Bearer {self.api_key}"
        return h

    def _base(self) -> str:
        return self.base_url or "https://generativelanguage.googleapis.com/v1beta"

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
        out = []
        for row in data.get("models") or []:
            mid = str(row.get("name") or "").removeprefix("models/")
            if not mid or "embedding" in mid.lower():
                continue
            out.append(ModelInfo(id=mid, provider=self.id, name=str(row.get("displayName") or mid),
                                 capabilities=guess_capabilities(mid)))
        return out

    def stream_chat(self, model: str, messages: list[dict[str, Any]], **kwargs: Any) -> Iterator[dict[str, Any]]:
        system = "\n".join(m["content"] for m in messages if m.get("role") == "system")
        contents = []
        for m in messages:
            if m.get("role") == "system":
                continue
            role = "model" if m.get("role") == "assistant" else "user"
            contents.append({"role": role, "parts": [{"text": str(m.get("content") or "")}]})
        payload: dict[str, Any] = {"contents": contents}
        if system:
            payload["systemInstruction"] = {"parts": [{"text": system}]}
        raw = self._request(f"{self._base()}/models/{model or self.model}:streamGenerateContent?alt=sse",
                            method="POST", body=json.dumps(payload, ensure_ascii=False).encode("utf-8"))
        for block in raw.decode("utf-8", "replace").split("\n\n"):
            for line in block.splitlines():
                if not line.startswith("data:"):
                    continue
                try:
                    ev = json.loads(line[5:].strip())
                except ValueError:
                    continue
                for cand in ev.get("candidates") or []:
                    for part in (cand.get("content") or {}).get("parts") or []:
                        if part.get("text"):
                            yield {"type": "delta", "text": part["text"]}
                if ev.get("error"):
                    yield {"type": "error", "message": str(ev["error"])}
                    return

    def transcribe(self, data: bytes, filename: str = "audio.webm", model: str = "", language: str = "") -> str:
        ctype = mimetypes.guess_type(filename)[0] or "audio/mpeg"
        if ctype not in ("audio/mpeg", "audio/mp3", "audio/wav", "audio/webm", "audio/ogg", "audio/mp4"):
            ctype = "audio/mpeg"
        payload = {
            "contents": [{"role": "user", "parts": [{"inline_data": {"mime_type": ctype, "data": base64.b64encode(data).decode("ascii")}}]}],
        }
        if language:
            payload["systemInstruction"] = {"parts": [{"text": f"Transcribe the audio in {language}. Output only the transcript."}]}
        else:
            payload["systemInstruction"] = {"parts": [{"text": "Transcribe the audio faithfully. Output only the transcript."}]}
        mdl = model or self.model or "gemini-4-neon"
        raw = self._request(f"{self._base()}/models/{mdl}:generateContent",
                            method="POST", body=json.dumps(payload, ensure_ascii=False).encode("utf-8"))
        ev = json.loads(raw.decode("utf-8"))
        for cand in ev.get("candidates") or []:
            for part in (cand.get("content") or {}).get("parts") or []:
                if part.get("text"):
                    return str(part["text"]).strip()
        return ""


class GeminiGatewayProvider(OpenAICompatibleProvider):
    """OpenAI-compatible chat plus Gemini native audio transcription over Bearer auth."""
    id = "gemini-gateway"
    label = "Gemini Gateway"

    def url(self, path: str) -> str:
        root = self.base_url.rstrip("/")
        if root.endswith("/v1"):
            return root + path
        return root + "/v1" + path

    def _root(self) -> str:
        root = self.base_url.rstrip("/")
        return root[:-3] if root.endswith("/v1") else root

    def transcribe(self, data: bytes, filename: str = "audio.webm", model: str = "", language: str = "") -> str:
        ctype = mimetypes.guess_type(filename)[0] or "audio/mpeg"
        if ctype not in ("audio/mpeg", "audio/mp3", "audio/wav", "audio/webm", "audio/ogg", "audio/mp4"):
            ctype = "audio/mpeg"
        payload = {
            "contents": [{"role": "user", "parts": [{"inline_data": {
                "mime_type": ctype, "data": base64.b64encode(data).decode("ascii")}}]}],
            "systemInstruction": {"parts": [{"text":
                f"Transcribe the audio in {language or 'Chinese'}. Output only the transcript."}]},
        }
        mdl = model or self.model or "gemini-4-neon"
        url = f"{self._root()}/v1beta/models/{mdl}:generateContent"
        raw = self._request(url, method="POST",
                            body=json.dumps(payload, ensure_ascii=False).encode("utf-8"))
        ev = json.loads(raw.decode("utf-8"))
        for cand in ev.get("candidates") or []:
            for part in (cand.get("content") or {}).get("parts") or []:
                if part.get("text"):
                    return str(part["text"]).strip()
        return ""
