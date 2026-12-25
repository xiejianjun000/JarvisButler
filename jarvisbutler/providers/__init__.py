"""Provider registry."""
from __future__ import annotations

from typing import Any

from .anthropic import AnthropicProvider
from .base import Capabilities, ModelInfo, Provider, ProviderError
from .ollama import OllamaProvider
from .openai_compat import GeminiGatewayProvider, GeminiNativeProvider, OpenAICompatibleProvider

PROVIDERS: dict[str, type[Provider]] = {
    "openai-compat": OpenAICompatibleProvider,
    "gemini": GeminiNativeProvider,
    "gemini-gateway": GeminiGatewayProvider,
    "anthropic": AnthropicProvider,
    "ollama": OllamaProvider,
}

LABELS: dict[str, str] = {k: v.label for k, v in PROVIDERS.items()}


def create(item: dict[str, Any], api_key: str = "") -> Provider:
    pid = str(item.get("id") or "")
    cls = PROVIDERS.get(pid)
    if cls is None:
        raise ProviderError(f"未知模型供应商：{pid}")
    return cls(base_url=str(item.get("base_url") or ""), api_key=api_key,
               model=str(item.get("model") or ""))


__all__ = ["PROVIDERS", "LABELS", "Capabilities", "ModelInfo", "Provider", "ProviderError", "create"]
