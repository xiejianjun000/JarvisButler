"""Speech-to-text dispatch through the active model provider."""
from __future__ import annotations

from typing import Any

from ..core.router import Router
from ..providers.base import ProviderError


def transcribe(router: Router, data: bytes, filename: str = "audio.webm",
               language: str = "zh-CN", provider_id: str = "", model: str = "") -> dict[str, Any]:
    if not data:
        return {"ok": False, "error": "录音为空"}
    try:
        item, p = router.resolve(provider_id, model)
        text = p.transcribe(data, filename, model=model, language=language)
        if not text:
            return {"ok": False, "error": f"当前模型服务不支持音频转写：{p.label} / {item['model']}"}
        return {"ok": True, "text": text, "provider": p.id, "model": item["model"]}
    except ProviderError as exc:
        return {"ok": False, "error": str(exc)}
