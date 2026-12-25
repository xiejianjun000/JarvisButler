"""Local configuration. Secrets are never stored here."""
from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any


def home() -> Path:
    p = Path(os.environ.get("JARVISBUTLER_HOME") or (Path.home() / ".jarvisbutler"))
    p.mkdir(parents=True, exist_ok=True)
    return p


def config_path() -> Path:
    return home() / "config.json"


def db_path() -> Path:
    return home() / "sessions.sqlite3"


DEFAULT_CONFIG: dict[str, Any] = {
    "version": 1,
    "providers": [],
    "active_provider": "",
    "active_model": "",
    "voice": {
        "language": "zh-CN",
        "mode": "push",
        "stt": "auto",
        "tts": "auto",
        "voice": "",
    },
    "security": {
        "require_confirm": True,
        "allowed_dirs": [],
    },
}


def load() -> dict[str, Any]:
    p = config_path()
    if not p.exists():
        return json.loads(json.dumps(DEFAULT_CONFIG))
    try:
        raw = json.loads(p.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return json.loads(json.dumps(DEFAULT_CONFIG))
    cfg = json.loads(json.dumps(DEFAULT_CONFIG))
    for key, value in raw.items():
        if isinstance(value, dict) and isinstance(cfg.get(key), dict):
            cfg[key].update(value)
        else:
            cfg[key] = value
    return cfg


def save(cfg: dict[str, Any]) -> None:
    p = config_path()
    tmp = p.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(cfg, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    os.replace(tmp, p)
    try:
        os.chmod(p, 0o600)
    except OSError:
        pass


def provider_config(cfg: dict[str, Any], provider_id: str) -> dict[str, Any] | None:
    for item in cfg.get("providers") or []:
        if item.get("id") == provider_id:
            return item
    return None


def upsert_provider(cfg: dict[str, Any], item: dict[str, Any]) -> None:
    providers = cfg.setdefault("providers", [])
    pid = str(item.get("id") or "").strip()
    for i, old in enumerate(providers):
        if old.get("id") == pid:
            providers[i] = {**old, **item}
            return
    providers.append(item)
