"""Plugin registry with explicit permission gate and execution preview."""
from __future__ import annotations

import inspect
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable

from .. import config


@dataclass
class Plugin:
    name: str
    description: str
    permissions: list[str] = field(default_factory=list)
    handler: Callable[..., Any] | None = None
    high_risk: bool = False


class PluginHub:
    def __init__(self, cfg: dict[str, Any] | None = None):
        self.cfg = cfg if cfg is not None else config.load()
        self.plugins: dict[str, Plugin] = {}

    def register(self, plugin: Plugin) -> None:
        self.plugins[plugin.name] = plugin

    def preview(self, name: str, args: dict[str, Any]) -> dict[str, Any]:
        p = self.plugins.get(name)
        if not p:
            return {"ok": False, "error": f"未注册插件：{name}"}
        cfg = self.cfg.get("security") or {}
        allowed = set(cfg.get("allowed_dirs") or [])
        for path_key in ("path", "directory", "dir"):
            target = args.get(path_key)
            if target and allowed and not any(str(Path(target).resolve()).startswith(str(Path(d).resolve())) for d in allowed):
                return {"ok": False, "error": f"路径不在授权目录内：{target}"}
        return {"ok": True, "plugin": name, "permissions": p.permissions,
                "high_risk": p.high_risk, "args": args,
                "require_confirm": bool(cfg.get("require_confirm", True)) or p.high_risk}

    def execute(self, name: str, args: dict[str, Any], confirmed: bool = False) -> dict[str, Any]:
        prev = self.preview(name, args)
        if not prev["ok"]:
            return prev
        if prev["require_confirm"] and not confirmed:
            return {"ok": False, "needs_confirm": True, "preview": prev}
        p = self.plugins[name]
        if p.handler is None:
            return {"ok": False, "error": "插件未绑定执行函数"}
        try:
            result = p.handler(**args)
            if inspect.isawaitable(result):
                return {"ok": False, "error": "异步插件需由宿主运行时调度"}
            return {"ok": True, "result": result}
        except Exception as exc:
            return {"ok": False, "error": str(exc)}

    def list(self) -> list[dict[str, Any]]:
        return [{"name": p.name, "description": p.description,
                 "permissions": p.permissions, "high_risk": p.high_risk}
                for p in self.plugins.values()]
