# Security Policy

## Supported versions

| Version | Supported |
|---|---|
| 0.1.x | Yes |

## Reporting a vulnerability

Use GitHub's private vulnerability reporting for this repository. Do not open a public issue for security bugs. Include reproduction steps and affected component.

## Design boundaries

- The local HTTP server binds to `127.0.0.1` by default. Do not expose it to untrusted networks without authentication.
- API keys are read from environment variables or the OS keyring, never stored in `config.json`.
- Plugin execution requires a preview and explicit confirmation; `allowed_dirs` restricts file access.
- Avoid sending sensitive content to untrusted model gateways.

## Secret scanning

CI checks every commit for common key patterns. Never paste a real key into issues, screenshots, or test fixtures.
