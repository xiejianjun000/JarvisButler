# JarvisButler · 贾维斯智能管家

**你的电脑，你的 AI，你做主。**

[English](README.md) · [路线图](ROADMAP.md) · [安全策略](SECURITY.md) · [隐私说明](PRIVACY.md)

JarvisButler 是一款开源、跨平台的桌面 AI 助手。**在输入框选一次模型，打字和说话都用它**，不需要再单独配置“语音大脑”或快速回退模型。

## 为什么做它

- **一个模型选择**：文字与语音共用当前模型，换模型不用换工作流。
- **不绑定厂商**：OpenAI 兼容网关、Gemini、Anthropic、本地 Ollama 均通过适配器接入。
- **上手极简**：核心运行不依赖 Node.js、Rust 或 pip 安装包，只需 Python 3.10+；离线语音为可选增强。
- **离线语音识别**：优先使用本机 sherpa-onnx 中文流式模型转写，录音无需上传；不依赖浏览器 Web Speech API。可选回退到支持音频的模型服务。
- **一键自检**：检查运行环境、凭据、模型连接、语音与本地工具。
- **密钥不落配置**：密钥只存环境变量或系统钥匙串，不写 `config.json`，更不进仓库。

## 快速开始

macOS、Windows、Linux 均可，需 Python 3.10+。

```bash
python3 -m jarvisbutler serve
# macOS 可直接双击 scripts/start.command
# Windows 可运行 scripts/start.bat
```

打开 <http://127.0.0.1:8765>：

1. 点右上角模型名 →「管理模型 / 添加连接」。
2. 选择类型、填写 Base URL 与 API Key；本地 Ollama 无需密钥。
3. 在模型列表直接选模型，开始打字或点击麦克风。

### 用环境变量提供密钥

```bash
export JARVISBUTLER_API_KEY="你的密钥"
python3 -m jarvisbutler serve
```

也可存入系统钥匙串：

```bash
python3 -m jarvisbutler set-key openai-compat
```

无密钥示例见 `config.example.json`。

### 启用离线中文语音识别（可选）

核心程序零依赖；需要完全离线、不上传录音的中文识别时：

```bash
pip install -e ".[voice]"
mkdir -p ~/.jarvisbutler/models
curl -L -o ~/.jarvisbutler/models/asr.tar.bz2 \
  https://github.com/k2-fsa/sherpa-onnx/releases/download/asr-models/sherpa-onnx-streaming-zipformer-small-ctc-zh-int8-2025-04-01.tar.bz2
tar xjf ~/.jarvisbutler/models/asr.tar.bz2 -C ~/.jarvisbutler/models
```

启用后，`/api/stt` 优先走本地流式识别，模型服务仅作可选回退；播报优先服务端合成，失败时回退浏览器语音。当前麦克风采集由浏览器 `MediaRecorder` 完成，尚未替换为原生音频采集与 Silero VAD。

## 模块结构

```text
浏览器界面（文字 / 录音采集 / 自检）
        ↕ 本机 HTTP + SSE
本地 Python 服务（核心仅标准库）
        ↕
路由核心 → 模型适配器 → 任意模型
        ↕              ↕
SQLite 会话    本地 sherpa-onnx 流式识别 / 播报
        ↕
插件中心 → 权限预览 → 人工确认
```

| 路径 | 职责 |
|---|---|
| `jarvisbutler/providers/` | 模型适配器与能力识别 |
| `jarvisbutler/core/router.py` | 文字语音统一模型路由、流式与取消 |
| `jarvisbutler/core/session.py` | 会话持久化与上下文 |
| `jarvisbutler/core/plugins.py` | 插件注册、权限预览与确认闸门 |
| `jarvisbutler/core/doctor.py` | 一键自检 |
| `jarvisbutler/voice/` | 本地离线识别、模型转写回退与播报派发 |
| `jarvisbutler/web/` | 免构建前端界面 |

## 安全边界

- 模型只接收对话内容；插件执行必须经过操作预览与人工确认。
- API Key 只从环境变量或系统钥匙串读取，不写入配置文件。
- 本地服务默认只监听 `127.0.0.1`。
- 详见 [SECURITY.md](SECURITY.md) 与 [PRIVACY.md](PRIVACY.md)。

## 开发与测试

```bash
python3 -m unittest discover -s tests -v
```

核心运行时零第三方依赖；可选安装 `keyring` 启用系统钥匙串，`pip install -e ".[voice]"` 启用离线语音识别。

## 当前状态

v0.1.0 为首个公开早期版本，已补齐离线中文流式识别。原生安装包、原生音频采集与 Silero VAD、MCP 客户端见 [路线图](ROADMAP.md)。已配置 macOS、Windows、Linux 与 Python 3.10–3.13 的 CI。

## 许可

Apache-2.0，见 [LICENSE](LICENSE) 与 [NOTICE](NOTICE)。
