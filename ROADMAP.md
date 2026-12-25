# Roadmap

## v0.1.0 (current)

- [x] Single model choice for text and voice
- [x] OpenAI-compatible, Gemini, Anthropic, Ollama adapters
- [x] Streaming chat, session persistence, cancellation
- [x] Browser recording capture, local offline STT (sherpa-onnx), provider STT fallback, server/browser TTS
- [x] One-click Doctor
- [x] Plugin permission gate and execution preview
- [x] Zero-dependency cross-platform local server

## v0.2.0

- [ ] Native macOS / Windows / Linux installers
- [ ] MCP client integration with per-tool permission scopes
- [ ] Native audio capture (miniaudio) and Silero VAD to remove browser capture dependency
- [ ] Larger Chinese streaming ASR model and Chinese number/date normalization
- [ ] Chinese number/date/unit normalization and user vocabulary

## v0.3.0

- [ ] Realtime voice protocols (OpenAI Realtime / Gemini Live)
- [ ] Screen and selected-text context with explicit consent
- [ ] Task queue, pause/resume, and audited execution history

## v1.0.0

- [ ] Signed releases, SBOM, reproducible builds
- [ ] Published compatibility matrix across OS and CPU architectures
- [ ] Stable plugin SDK and extension registry
