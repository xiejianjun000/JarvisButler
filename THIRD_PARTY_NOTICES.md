# Third-Party Notices

v0.1.0 runtime uses only the Python standard library and built-in browser APIs.

| Component | License | Usage |
|---|---|---|
| Python standard library | PSF License | Local server, HTTP/SSE, SQLite |
| Optional `keyring` | Python Software Foundation License | OS credential storage |
| Optional `sherpa-onnx` (`.[voice]`) | Apache-2.0 | Local streaming Chinese ASR engine |

Optional offline ASR model weights (`sherpa-onnx-streaming-zipformer-small-ctc-zh-int8-2025-04-01`) are downloaded by the user into `~/.jarvisbutler/models` and are **not bundled** in this repository. Model weights are governed by their own upstream license; verify the license on the k2-fsa/sherpa-onnx release page before commercial distribution.

Other planned optional components must be listed here with their own license and model weights license before inclusion: Silero VAD (MIT), miniaudio (MIT), whisper.cpp (MIT), SenseVoice (model license to be verified).
