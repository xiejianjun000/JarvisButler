# Privacy

JarvisButler runs locally on your computer.

- **Stored locally**: `~/.jarvisbutler/config.json` (no API keys), `~/.jarvisbutler/sessions.sqlite3` (conversation history).
- **API keys**: environment variables or OS keyring only.
- **Sent to model providers**: your prompts and, when you use voice, audio or transcripts sent to the provider you explicitly configured.
- **Telemetry**: none in v0.1.0.
- **Deletion**: delete `~/.jarvisbutler/` to remove all local configuration and conversation history.

Your voice recordings are not retained by JarvisButler after transcription.
