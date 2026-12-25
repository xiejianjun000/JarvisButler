"""Text-to-speech dispatch; falls back to browser speech synthesis."""
from __future__ import annotations

from typing import Any

from ..core.router import Router
from ..providers.base import ProviderError


def synthesize(router: Router, text: str, voice: str = "", provider_id: str = "") -> dict[str, Any]:
    if not text.strip():
        return {"ok": False, "error": "文本为空"}
    try:
        _, p = router.resolve(provider_id)
        audio = p.synthesize(text, voice=voice)
        if not audio:
            return {"ok": False, "fallback": "browser", "error": "当前模型服务不支持语音合成"}
        return {"ok": True, "audio": audio, "provider": p.id, "content_type": "audio/mpeg"}
    except ProviderError as exc:
        return {"ok": False, "fallback": "browser", "error": str(exc)}
