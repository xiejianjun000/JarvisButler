"""Speech-to-text: local streaming ASR first, model provider as optional fallback."""
from __future__ import annotations

import os
from typing import Any

from ..core.router import Router
from ..providers.base import ProviderError
from . import local_asr


def transcribe(router: Router, data: bytes, filename: str = "audio.webm",
               language: str = "zh-CN", provider_id: str = "", model: str = "") -> dict[str, Any]:
    if not data:
        return {"ok": False, "error": "录音为空"}
    errors: list[str] = []
    prefer_local = os.environ.get("JARVISBUTLER_STT_PREFER", "local") != "remote"

    if prefer_local and local_asr.available():
        try:
            text = local_asr.transcribe(data, filename, language)
            if text:
                return {"ok": True, "text": text,
                        "provider": "offline-sherpa-onnx", "model": local_asr.DEFAULT_MODEL}
        except Exception as exc:
            errors.append(f"离线识别失败：{exc}")

    try:
        item, p = router.resolve(provider_id, model)
        text = p.transcribe(data, filename, model=model, language=language)
        if text:
            return {"ok": True, "text": text, "provider": p.id, "model": item["model"]}
        errors.append(f"当前模型服务不支持音频转写：{p.label} / {item['model']}")
    except ProviderError as exc:
        errors.append(str(exc))
    return {"ok": False, "error": "；".join(errors)}
