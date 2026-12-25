"""Command line entry point."""
from __future__ import annotations

import argparse
import json
import os

from . import __version__, credentials
from .core.doctor import run as run_doctor
from .core.router import Router
from .server import serve


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(prog="jarvisbutler", description="JarvisButler desktop assistant")
    p.add_argument("--version", action="version", version=__version__)
    sub = p.add_subparsers(dest="cmd")
    sub.add_parser("serve", help="Start the local app server")
    sub.add_parser("doctor", help="Run a one-click self-check")
    sub.add_parser("models", help="List models of the active provider")
    key = sub.add_parser("set-key", help="Store an API key in the OS keyring")
    key.add_argument("provider")
    key.add_argument("api_key", nargs="?", help="Omit to read from stdin")
    a = p.parse_args(argv)

    if a.cmd == "doctor":
        print(json.dumps(run_doctor(), ensure_ascii=False, indent=2))
        return 0
    if a.cmd == "models":
        print(json.dumps(Router().models(), ensure_ascii=False, indent=2))
        return 0
    if a.cmd == "set-key":
        import sys
        secret = a.api_key or sys.stdin.read().strip()
        where = credentials.set_key(a.provider, secret)
        print(f"API key stored in {where} for {a.provider}")
        return 0
    host = os.environ.get("JARVISBUTLER_HOST", "127.0.0.1")
    port = int(os.environ.get("JARVISBUTLER_PORT", "8765"))
    serve(host, port)
    return 0
