# JarvisButler

**Your Computer. Your AI. Your Control.**

[中文文档](README.zh-CN.md) · [Roadmap](ROADMAP.md) · [Security](SECURITY.md) · [Privacy](PRIVACY.md)

JarvisButler is an open-source, cross-platform desktop AI assistant. Pick one model, then talk or type. Text and voice share the same model selection, so you do not have to configure a separate "voice brain".

## Why JarvisButler

- **One model choice**: the model you pick in the composer is used for both chat and speech.
- **Provider agnostic**: OpenAI-compatible gateways, Gemini, Anthropic, and local Ollama through small adapters.
- **Simple setup**: core needs only Python 3.10+ — no Node.js, Rust, or mandatory pip packages. Offline speech is an optional add-on.
- **Offline speech first**: local sherpa-onnx streaming Chinese ASR transcribes on your machine without uploading audio and without Web Speech API. Falls back to an audio-capable model provider when offline ASR is not installed.
- **One-click Doctor**: checks runtime, credentials, model connection, voice, and local tools.
- **Secrets stay out of config**: API keys live in environment variables or the OS keyring, never in `config.json` or the repository.

## Quick start

Requires Python 3.10+ on macOS, Windows, or Linux.

```bash
python3 -m jarvisbutler serve
# or on macOS double-click scripts/start.command
# or on Windows run scripts/start.bat
```

Open <http://127.0.0.1:8765>.

1. Click the model chip in the top right, then **Manage models**.
2. Choose a provider type, enter Base URL and API key (or connect local Ollama with no key).
3. Pick a model from the list. Start typing or click the microphone.

### Environment variable key

```bash
export JARVISBUTLER_API_KEY="your-key"
# or provider-specific:
export JARVISBUTLER_OPENAI_COMPAT_API_KEY="your-key"
python3 -m jarvisbutler serve
```

Or store it in the OS keyring:

```bash
python3 -m jarvisbutler set-key openai-compat
```

`config.example.json` contains a non-secret example. Copy it to `~/.jarvisbutler/config.json` if you want to preconfigure providers.

### Optional: offline Chinese speech recognition

```bash
pip install -e ".[voice]"
mkdir -p ~/.jarvisbutler/models
curl -L -o ~/.jarvisbutler/models/asr.tar.bz2 \
  https://github.com/k2-fsa/sherpa-onnx/releases/download/asr-models/sherpa-onnx-streaming-zipformer-small-ctc-zh-int8-2025-04-01.tar.bz2
tar xjf ~/.jarvisbutler/models/asr.tar.bz2 -C ~/.jarvisbutler/models
```

Once installed, `/api/stt` uses the local streaming model first. Microphone capture is still handled by browser `MediaRecorder`; native audio capture and Silero VAD are pending.

## Architecture

```text
Browser UI (text / recording capture / doctor)
        ↕ localhost HTTP + SSE
Local Python server (stdlib core)
        ↕
Router → Provider adapters → Any model
        ↕              ↕
SQLite sessions    Local sherpa-onnx ASR / TTS
        ↕
PluginHub → permission gate → confirmed execution
```

Modules:

| Path | Responsibility |
|---|---|
| `jarvisbutler/providers/` | Provider adapters and capability detection |
| `jarvisbutler/core/router.py` | One model choice for text and voice, streaming, cancellation |
| `jarvisbutler/core/session.py` | SQLite conversations and context |
| `jarvisbutler/core/plugins.py` | Plugin registry, preview and confirmation gate |
| `jarvisbutler/core/doctor.py` | One-click self-check |
| `jarvisbutler/voice/` | Local offline ASR, provider STT fallback, TTS dispatch |
| `jarvisbutler/web/` | Zero-build web UI |

## Security model

- Models receive conversation content only; tool execution requires an explicit preview and confirmation.
- API keys are read from environment variables or OS keyring and are never written to `config.json`.
- The local server binds to `127.0.0.1` by default.
- See [SECURITY.md](SECURITY.md) and [PRIVACY.md](PRIVACY.md).

## Development

```bash
python3 -m unittest discover -s tests -v
```

The core has no third-party runtime dependencies. Optional extras: `keyring` for OS keyring storage, `.[voice]` for offline sherpa-onnx ASR.

## Status

v0.1.0 is an early public release with offline Chinese streaming ASR included. Native installers, native audio capture, Silero VAD, and MCP client are on the [Roadmap](ROADMAP.md). CI is configured for Python 3.10–3.13 across macOS, Windows, and Linux.

## License

Apache-2.0. See [LICENSE](LICENSE) and [NOTICE](NOTICE).
