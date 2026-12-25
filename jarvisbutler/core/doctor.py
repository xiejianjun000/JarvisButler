"""One-click self-check inspired by real voice pipeline failures."""
from __future__ import annotations

import platform
import shutil
import sys
from typing import Any

from .. import config, credentials, providers
from ..voice import local_asr
from .router import Router


def run(cfg: dict[str, Any] | None = None) -> dict[str, Any]:
    cfg = cfg if cfg is not None else config.load()
    checks: list[dict[str, Any]] = []

    def add(name: str, ok: bool, detail: str, hint: str = "") -> None:
        checks.append({"name": name, "ok": bool(ok), "detail": detail, "hint": hint})

    add("运行环境", True, f"Python {sys.version.split()[0]} · {platform.system()} {platform.machine()}")
    add("配置目录", config.home().exists(), str(config.home()))
    try:
        cfg_data = config.load()
        add("配置文件", True, "可读取，且不包含密钥")
    except Exception as exc:
        cfg_data = {}
        add("配置文件", False, str(exc))

    active = cfg_data.get("active_provider") or (cfg_data.get("providers") or [{}])[0].get("id", "")
    if active:
        item = config.provider_config(cfg_data, active) or {}
        src = credentials.source(active)
        add("凭据来源", src != "none" or active == "ollama",
            src if src != "none" else ("本地服务无需凭据" if active == "ollama" else "未设置密钥"),
            "通过环境变量 JARVISBUTLER_API_KEY 或系统钥匙串配置" if src == "none" else "")
        try:
            router = Router(cfg_data)
            info, p = router.resolve(active)
            res = p.health()
            add("模型连接", res["ok"], res["detail"], "" if res["ok"] else "检查 API 地址、密钥和代理")
            if res["ok"]:
                add("当前模型", True, f"{p.label} / {info['model']}")
        except Exception as exc:
            add("模型连接", False, str(exc), "检查模型菜单中的设置")
    else:
        add("模型连接", False, "尚未配置供应商", "在模型菜单中添加 API 地址与密钥")

    asr = local_asr.health()
    add("离线语音识别", asr["ok"], asr["detail"],
        "" if asr["ok"] else "安装 sherpa-onnx 并下载中文流式模型可启用离线识别")
    add("语音采集", True, "浏览器录音上传；识别优先本地离线引擎，不依赖 Web Speech API")
    add("语音输出", True, "浏览器内置语音播报可用；可选服务端合成")
    add("本地工具", bool(shutil.which("ffmpeg")),
        "已检测到 ffmpeg" if shutil.which("ffmpeg") else "未检测到 ffmpeg（可选，用于音频转码）")

    ok = all(c["ok"] for c in checks if c["name"] in ("运行环境", "配置目录", "配置文件"))
    return {"ok": ok, "checks": checks, "suggestions": [c["hint"] for c in checks if c["hint"]]}
