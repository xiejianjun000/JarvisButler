/* Voice engine: independent recording, upload STT, and browser/server TTS. */
(function () {
  "use strict";

  class VoiceEngine {
    constructor(opts) {
      this.lang = opts.lang || "zh-CN";
      this.mode = opts.mode || "push";
      this.onText = opts.onText || (() => {});
      this.onStatus = opts.onStatus || (() => {});
      this.recorder = null;
      this.stream = null;
      this.chunks = [];
      this.speaking = false;
      this.continuous = false;
      this.audioCtx = null;
      this.analyser = null;
      this.vadTimer = null;
      this.silence = 0;
    }

    async start() {
      if (this.recorder && this.recorder.state === "recording") return;
      this.stopSpeak();
      this.stream = await navigator.mediaDevices.getUserMedia({ audio: true });
      this.chunks = [];
      const mime = ["audio/webm;codecs=opus", "audio/webm", "audio/mp4"].find(
        (m) => window.MediaRecorder && MediaRecorder.isTypeSupported(m)
      );
      this.recorder = mime ? new MediaRecorder(this.stream, { mimeType: mime }) : new MediaRecorder(this.stream);
      this.recorder.ondataavailable = (e) => { if (e.data && e.data.size) this.chunks.push(e.data); };
      this.recorder.onstop = async () => {
        const blob = new Blob(this.chunks, { type: this.recorder.mimeType || "audio/webm" });
        this._release();
        if (blob.size < 800) { this.onStatus("录音太短，请重试"); return; }
        this.onStatus("正在识别…");
        const fd = new FormData();
        fd.append("file", blob, "voice.webm");
        fd.append("language", this.lang);
        try {
          const r = await fetch("/api/stt", { method: "POST", body: fd });
          const d = await r.json();
          if (!d.ok) throw new Error(d.error || "识别失败");
          this.onText(d.text);
        } catch (err) {
          this.onStatus("识别失败：" + err.message);
        }
      };
      this.recorder.start();
      this.onStatus("正在聆听…");
      if (this.mode === "continuous" || this.continuous) this._startVad();
    }

    stop() {
      if (this.recorder && this.recorder.state === "recording") this.recorder.stop();
      else this._release();
    }

    toggle() {
      if (this.recorder && this.recorder.state === "recording") this.stop();
      else this.start().catch((e) => this.onStatus("麦克风不可用：" + e.message));
    }

    _startVad() {
      try {
        this.audioCtx = this.audioCtx || new (window.AudioContext || window.webkitAudioContext)();
        const src = this.audioCtx.createMediaStreamSource(this.stream);
        this.analyser = this.audioCtx.createAnalyser();
        this.analyser.fftSize = 512;
        src.connect(this.analyser);
        const buf = new Uint8Array(this.analyser.fftSize);
        this.silence = 0;
        clearInterval(this.vadTimer);
        this.vadTimer = setInterval(() => {
          if (!this.recorder || this.recorder.state !== "recording") return;
          this.analyser.getByteTimeDomainData(buf);
          let sum = 0;
          for (let i = 0; i < buf.length; i++) { const d = (buf[i] - 128) / 128; sum += d * d; }
          const rms = Math.sqrt(sum / buf.length);
          if (rms < 0.012) this.silence++;
          else this.silence = 0;
          if (this.silence >= 18) { clearInterval(this.vadTimer); this.stop(); }
        }, 100);
      } catch (_) {}
    }

    _release() {
      clearInterval(this.vadTimer);
      if (this.stream) this.stream.getTracks().forEach((t) => t.stop());
      this.stream = null;
      this.audioCtx = null;
      this.analyser = null;
    }

    stopSpeak() {
      this.speaking = false;
      try { window.speechSynthesis?.cancel(); } catch (_) {}
    }

    async speak(text) {
      this.stopSpeak();
      const clean = String(text || "").replace(/```[\s\S]*?```/g, " ").slice(0, 1200);
      if (!clean.trim()) return;
      try {
        const r = await fetch("/api/tts", {
          method: "POST", headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ text: clean })
        });
        if (r.ok && (r.headers.get("content-type") || "").startsWith("audio/")) {
          const blob = await r.blob();
          const url = URL.createObjectURL(blob);
          const audio = new Audio(url);
          this.speaking = true;
          audio.onended = () => { this.speaking = false; URL.revokeObjectURL(url); };
          await audio.play();
          return;
        }
      } catch (_) {}
      if (!window.speechSynthesis) return;
      const u = new SpeechSynthesisUtterance(clean);
      u.lang = this.lang;
      this.speaking = true;
      u.onend = () => { this.speaking = false; };
      window.speechSynthesis.speak(u);
    }
  }

  window.JarvisVoice = VoiceEngine;
})();
