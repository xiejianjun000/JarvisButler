@echo off
cd /d "%~dp0.."
if "%JARVISBUTLER_PORT%"=="" set JARVISBUTLER_PORT=8765
start "" "http://127.0.0.1:%JARVISBUTLER_PORT%"
python -m jarvisbutler serve
