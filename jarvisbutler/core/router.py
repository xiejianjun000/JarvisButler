"""Unified chat router: one model choice drives text and voice."""
from __future__ import annotations

import json
import threading
import time
from typing import Any, Iterator

from .. import config, credentials, providers
from ..providers.base import Provider, ProviderError
from .session import Store

SYSTEM_PROMPT = (
    "你是 JarvisButler，用户的桌面 AI 助手。用简洁、准确的中文回答。"
    "不要输出内部标记、调试信息或未经证实的事实。"
)


class Router:
    def __init__(self, cfg: dict[str, Any] | None = None, store: Store | None = None):
        self.cfg = cfg if cfg is not None else config.load()
        self.store = store or Store()
        self._active: dict[str, Provider] = {}
        self._lock = threading.RLock()

    def resolve(self, provider_id: str = "", model: str = "") -> tuple[dict[str, Any], Provider]:
        cfg = self.cfg
        pid = provider_id or cfg.get("active_provider") or ""
        item = config.provider_config(cfg, pid)
        if item is None:
            for candidate in cfg.get("providers") or []:
                if candidate.get("base_url") or credentials.get(candidate.get("id", "")):
                    item = candidate
                    pid = candidate["id"]
                    break
        if item is None:
            raise ProviderError("尚未连接模型。请在模型菜单中填写 API 地址与密钥，或连接本地 Ollama。")
        key = credentials.get(pid)
        if item.get("id") == "ollama":
            key = ""
        elif not key:
            raise ProviderError(f"供应商 {pid} 缺少 API Key。请通过环境变量或系统钥匙串设置。")
        p = providers.create(item, key)
        mdl = model or cfg.get("active_model") or item.get("model") or ""
        if not mdl:
            found = p.list_models()
            mdl = found[0].id if found else ""
        if not mdl:
            raise ProviderError(f"供应商 {pid} 没有可用模型，请填写模型名称。")
        with self._lock:
            self._active[pid] = p
        return {**item, "model": mdl}, p

    def check(self, provider_id: str = "") -> dict[str, Any]:
        try:
            item, p = self.resolve(provider_id)
            models = p.list_models()
            return {"ok": True, "provider": p.id, "label": p.label,
                    "model": item["model"], "models": [m.to_dict() for m in models],
                    "credential_source": credentials.source(p.id)}
        except ProviderError as exc:
            return {"ok": False, "error": str(exc)}

    def models(self, provider_id: str = "") -> dict[str, Any]:
        try:
            _, p = self.resolve(provider_id)
            return {"provider": p.id, "models": [m.to_dict() for m in p.list_models()]}
        except ProviderError as exc:
            return {"provider": provider_id, "models": [], "error": str(exc)}

    def select(self, provider_id: str, model: str, session_id: str = "") -> dict[str, Any]:
        pid = str(provider_id or "").strip()
        mdl = str(model or "").strip()
        item = config.provider_config(self.cfg, pid)
        if item is None:
            raise ProviderError(f"未知供应商：{pid}")
        self.cfg["active_provider"] = pid
        self.cfg["active_model"] = mdl
        item["model"] = mdl
        config.save(self.cfg)
        if session_id:
            self.store.set_model(session_id, pid, mdl)
        return {"provider": pid, "model": mdl}

    def history(self, sid: str) -> list[dict[str, Any]]:
        rows = self.store.messages(sid)
        return [{"role": r["role"], "content": r["content"]} for r in rows]

    def stream(self, sid: str, text: str, provider_id: str = "", model: str = "") -> Iterator[dict[str, Any]]:
        session = self.store.get_session(sid) or self.store.create_session()
        pid = provider_id or session.get("provider") or ""
        mdl = model or session.get("model") or ""
        try:
            item, p = self.resolve(pid, mdl)
        except ProviderError as exc:
            yield {"type": "error", "message": str(exc)}
            return

        cancel = self.store.clear_cancel(sid)
        p.reset()
        p._cancel = cancel
        messages = [{"role": "system", "content": SYSTEM_PROMPT}] + self.history(sid)
        messages.append({"role": "user", "content": text})
        self.store.add_message(sid, "user", text, p.id, item["model"])
        yield {"type": "meta", "provider": p.id, "model": item["model"], "session": sid}
        parts: list[str] = []
        t0 = time.time()
        try:
            for ev in p.stream_chat(item["model"], messages):
                if cancel.is_set():
                    yield {"type": "cancelled"}
                    return
                if ev.get("type") == "delta" and ev.get("text"):
                    parts.append(ev["text"])
                    yield ev
                elif ev.get("type") == "error":
                    yield ev
                    return
        except ProviderError as exc:
            yield {"type": "error", "message": str(exc)}
            return
        answer = "".join(parts)
        if answer:
            self.store.add_message(sid, "assistant", answer, p.id, item["model"])
        yield {"type": "done", "chars": len(answer), "elapsed": round(time.time() - t0, 2)}
