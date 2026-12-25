# Contributing

Thank you for helping build JarvisButler.

## Before you start

- Read [README.md](README.md) and [ROADMAP.md](ROADMAP.md).
- Keep runtime dependencies minimal. v0.1.0 intentionally uses only the Python standard library.
- Never commit API keys, tokens, or personal data.

## Local workflow

```bash
python3 -m unittest discover -s tests -v
python3 -m jarvisbutler serve
```

## Pull requests

1. Fork and create a branch from `main`.
2. Add or update tests for behavior changes.
3. Run the full test suite and confirm no secrets appear in the diff.
4. Describe what changed, how it was verified, and any platform limitations.

## Coding rules

- Provider-specific logic belongs in `jarvisbutler/providers/`, never in the UI or router.
- Secrets must not be written to `config.json`, logs, or HTTP responses.
- Any new permissioned capability must go through `PluginHub` preview and confirmation.
