"""Offline streaming Chinese ASR via sherpa-onnx (no browser, no API key)."""
from __future__ import annotations

import array
import os
import shutil
import subprocess
import threading
from pathlib import Path
from typing import Any

DEFAULT_MODEL = "sherpa-onnx-streaming-zipformer-small-ctc-zh-int8-2025-04-01"
_SAMPLE_RATE = 16000
_lock = threading.Lock()
_engine: Any = None


def model_dir() -> Path:
    custom = os.environ.get("JARVISBUTLER_ASR_MODEL")
    if custom:
        return Path(custom)
    return Path.home() / ".jarvisbutler" / "models" / DEFAULT_MODEL


def available() -> bool:
    d = model_dir()
    if not (d / "model.int8.onnx").exists() or not (d / "tokens.txt").exists():
        return False
    try:
        import sherpa_onnx  # noqa: F401
    except ImportError:
        return False
    return True


def _get_engine() -> Any:
    global _engine
    with _lock:
        if _engine is None:
            import sherpa_onnx
            d = model_dir()
            _engine = sherpa_onnx.OnlineRecognizer.from_zipformer2_ctc(
                tokens=str(d / "tokens.txt"),
                model=str(d / "model.int8.onnx"),
                num_threads=2,
                sample_rate=_SAMPLE_RATE,
                feature_dim=80,
                decoding_method="greedy_search",
            )
    return _engine


def _to_pcm16(data: bytes, filename: str = "") -> bytes:
    """Convert WebM/MP3/WAV to mono 16kHz s16le PCM using ffmpeg."""
    ffmpeg = shutil.which("ffmpeg")
    if ffmpeg:
        proc = subprocess.run(
            [ffmpeg, "-v", "error", "-i", "pipe:0", "-f", "s16le",
             "-ac", "1", "-ar", str(_SAMPLE_RATE), "pipe:1"],
            input=data, stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=40,
        )
        if proc.returncode == 0 and proc.stdout:
            return proc.stdout
        raise RuntimeError("音频解码失败：" + (proc.stderr.decode("utf-8", "replace").strip()[:120] or "未知错误"))
    # Fallback: standard WAV with 16-bit mono at 16kHz.
    import wave
    import io
    with wave.open(io.BytesIO(data), "rb") as w:
        if w.getnchannels() != 1 or w.getsampwidth() != 2 or w.getframerate() != _SAMPLE_RATE:
            raise RuntimeError("未安装 ffmpeg，仅支持 16kHz 单声道 16-bit WAV")
        return w.readframes(w.getnframes())


def transcribe(data: bytes, filename: str = "audio.webm", language: str = "zh-CN") -> str:
    if not data:
        return ""
    if not available():
        raise RuntimeError("离线中文识别尚未安装：pip install sherpa-onnx 并下载中文流式模型")
    pcm = _to_pcm16(data, filename)
    samples = [x / 32768.0 for x in array.array("h", pcm)]
    rec = _get_engine()
    stream = rec.create_stream()
    chunk = _SAMPLE_RATE // 10  # 100ms streaming chunks
    text = ""
    for i in range(0, len(samples), chunk):
        stream.accept_waveform(_SAMPLE_RATE, samples[i:i + chunk])
        while rec.is_ready(stream):
            rec.decode_stream(stream)
        result = rec.get_result(stream).strip()
        if result:
            text = result
    return text


def health() -> dict[str, Any]:
    if available():
        return {"ok": True, "detail": f"离线中文流式识别就绪（{model_dir().name}）"}
    return {"ok": False, "detail": "离线语音模型未安装，识别将尝试当前模型服务或浏览器"}
