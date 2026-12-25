#!/bin/bash
# Double-click on macOS to start JarvisButler.
cd "$(dirname "$0")/.." || exit 1
python3 -m jarvisbutler serve &
PID=$!
sleep 1
open "http://127.0.0.1:${JARVISBUTLER_PORT:-8765}"
wait "$PID"
