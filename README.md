# JarvisButler

**Your Computer. Your AI. Your Control.**

[中文文档](README.zh-CN.md) · [Roadmap](ROADMAP.md) · [Security](SECURITY.md) · [Privacy](PRIVACY.md)

JarvisButler is an open-source, cross-platform desktop AI assistant. Pick one model, then talk or type. Text and voice share the same model selection, so you do not have to configure a separate "voice brain".

## Why JarvisButler

- **One model choice**: the model you pick in the composer is used for both chat and speech.
- **Provider agnostic**: OpenAI-compatible gateways, Gemini, Anthropic, and local Ollama through small adapters.
- **Simple setup**: no Node.js, Rust, Python packages, or model downloads required for v0.1.0. Only Python 3.10+.
- **Voice that degrades gracefully**: browser recording plus server STT when supported, browser speech synthesis fallback when server TTS is unavailable.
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

## Architecture

```text
Browser UI (text / voice / doctor)
        ↕ localhost HTTP + SSE
Local Python server (stdlib only)
        ↕
Router → Provider adapters → Any model
        ↕              ↕
SQLite sessions      STT / TTS dispatch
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
| `jarvisbutler/voice/` | STT and TTS dispatch |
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

No third-party runtime dependencies are required for v0.1.0. Optional `keyring` enables OS keyring storage on macOS/Windows/Linux.

## Status

v0.1.0 is an early public release. Native installers, MCP client, and offline local speech models are on the [Roadmap](ROADMAP.md). CI is configured for Python 3.10–3.13 across macOS, Windows, and Linux.

## License

Apache-2.0. See [LICENSE](LICENSE) and [NOTICE](NOTICE).
