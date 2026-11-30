# Client compatibility E2E for 0.3.0

`tests/client_compat_e2e.py` runs five pinned CLI clients against a deterministic API mock bound only to `127.0.0.1`:

| Client | Pinned version | Protocol / behavior checked |
| --- | --- | --- |
| OpenCode | 2.3.2 | OpenAI Chat Completions, streamed response |
| Claude Code | 2.1.330 | Anthropic Messages response through the gateway-compatible base URL |
| Cline CLI | 3.0.76 | OpenAI streaming plus the required `submit_and_exit` tool-completion handshake |
| Continue CLI | 1.5.47 | OpenAI-compatible streaming, custom model configuration |
| Aider | 0.86.2 | OpenAI-compatible streaming, non-interactive one-shot response |

The mock checks the exact `shadow-local` model id and a dummy bearer/API-key header. It never reads the maintainer's client credentials, changes personal client configuration, calls a remote provider, incurs provider usage, or writes into the repository. Every client's configuration and home directory is isolated under a temporary directory. The only accepted success marker is `CLIENT_E2E_OK`.

This is deterministic client/protocol contract coverage, not a claim of live-provider or model-quality parity. Real local-Qwen tool-loop evidence is recorded separately in `ROADMAP.md`. PR #34 adds the same five-client harness to `.github/workflows/client-app-e2e.yml` on Ubuntu 24.04, Windows 2022 and macOS; the release gate requires all three jobs to pass before the 0.3.0 tag.

Local run (after installing the exact client versions from the workflow):

```bash
python tests/client_compat_e2e.py
```

Launcher unit tests, including Windows `.cmd` handling:

```bash
python -m unittest discover -s tests -p 'test_client_compat_e2e.py' -v
```
