#!/usr/bin/env bash
# Start JarvisButler on Linux/macOS.
set -e
cd "$(dirname "$0")/.."
exec python3 -m jarvisbutler serve "$@"
