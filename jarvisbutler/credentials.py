"""API key storage. Environment variables and OS keyring only; never in config.json."""
from __future__ import annotations

import os
from typing import Callable

_SESSION: dict[str, str] = {}
_KEYRING_CHECKED = False
_KEYRING: Any = None


def _get_keyring() -> Any:
    global _KEYRING_CHECKED, _KEYRING
    if not _KEYRING_CHECKED:
        _KEYRING_CHECKED = True
        try:
            import keyring  # type: ignore
            _KEYRING = keyring
        except Exception:
            _KEYRING = None
    return _KEYRING


def _env_names(provider_id: str) -> list[str]:
    safe = "".join(c if c.isalnum() else "_" for c in provider_id).upper()
    return [f"JARVISBUTLER_{safe}_API_KEY", "JARVISBUTLER_API_KEY"]


def get(provider_id: str) -> str:
    for name in _env_names(provider_id):
        val = os.environ.get(name, "").strip()
        if val:
            return val
    kr = _get_keyring()
    if kr is not None:
        try:
            val = kr.get_password("jarvisbutler", provider_id) or ""
            if val:
                return val.strip()
        except Exception:
            pass
    return _SESSION.get(provider_id, "")


def set_key(provider_id: str, secret: str) -> str:
    """Return where the secret was stored: 'keyring' or 'session'."""
    secret = secret.strip()
    if not secret:
        return "none"
    kr = _get_keyring()
    if kr is not None:
        try:
            kr.set_password("jarvisbutler", provider_id, secret)
            return "keyring"
        except Exception:
            pass
    _SESSION[provider_id] = secret
    return "session"


def delete(provider_id: str) -> None:
    _SESSION.pop(provider_id, None)
    kr = _get_keyring()
    if kr is not None:
        try:
            kr.delete_password("jarvisbutler", provider_id)
        except Exception:
            pass


def source(provider_id: str) -> str:
    for name in _env_names(provider_id):
        if os.environ.get(name, "").strip():
            return f"env:{name}"
    kr = _get_keyring()
    if kr is not None:
        try:
            if kr.get_password("jarvisbutler", provider_id):
                return "keyring"
        except Exception:
            pass
    if provider_id in _SESSION:
        return "session"
    return "none"


def extract(value: str, patterns: tuple[str, ...]) -> str:
    """Public helper for secret scanning tests; never returns a real secret in logs."""
    lowered = value.lower()
    return next((p for p in patterns if p.lower() in lowered), "")
