# Client compatibility E2E for 0.3.0

`tests/client_compat_e2e.py` runs five pinned CLI clients against a deterministic API mock bound only to `127.0.0.1`:

| Client | Pinned version | Protocol / behavior checked |
| --- | --- | --- |
| OpenCode | 2.3.2 | OpenAI Chat Completions, streamed response |
| Claude Code | 2.1.330 | Anthropic Messages response through the gateway-compatible base URL |
| Cline CLI | 3.0.76 | OpenAI streaming plus the required `submit_and_exit` tool-completion handshake |
| Continue CLI | 1.5.47 | OpenAI-compatible streaming, custom model configuration |
| Aider | 0.86.2 | OpenAI-compatible streaming, non-interactive one-shot response, installed in an isolated runner venv |

The mock checks the exact `shadow-local` model id and a dummy bearer/API-key header. It never reads the maintainer's client credentials, changes personal client configuration, calls a remote provider, incurs provider usage, or writes into the repository. Every client's configuration and home directory is isolated under a temporary directory. The only accepted success marker is `CLIENT_E2E_OK`.

This is deterministic client/protocol contract coverage, not a claim of live-provider or model-quality parity. Real local-Qwen tool-loop evidence is recorded separately in `ROADMAP.md`. The latest five-client harness run on Ubuntu 24.04, Windows Server 2022 and macOS passed in Actions run `46342234807`; details are recorded below.

Local run (after installing the exact client versions from the workflow):

```bash
python tests/client_compat_e2e.py
```

Launcher unit tests, including Windows `.cmd` handling:

```bash
python -m unittest discover -s tests -p 'test_client_compat_e2e.py' -v
```


## Latest cross-platform result — 2026-11-30

Workflow run: [46342234807](https://github.com/Ninja7z/shadow/actions/runs/46342234807), PR #35, commit `da323b0` (Pi integration revalidation on the current main baseline).

| Runner | Client coverage | Authenticated mock requests | Result |
| --- | ---: | ---: | --- |
| Ubuntu 24.04 | 5/5 | 7 | PASS |
| Windows Server 2022 | 5/5 | 7 | PASS |
| macOS | 5/5 | 7 | PASS |

All three runners also passed the 8 launcher unit tests. Windows confirmed that the isolated OpenCode helper process was stopped before temporary-directory cleanup. The mock remains protocol/auth/streaming contract coverage only; it does not prove live-provider availability, inference quality or every provider/model combination.

## Latest cross-platform result — 2026-12-01

Workflow run: [46742435343](https://github.com/Ninja7z/shadow/actions/runs/46742435343), current `main` commit `300ad915d72e8ef319612231299f34bcf38731c4`, retry attempt 2.

| Runner | Client coverage | Result |
| --- | ---: | --- |
| Ubuntu 24.04 | 5/5 | PASS |
| Windows Server 2022 | 5/5 | PASS |
| macOS | 5/5 | PASS |

The first attempt's macOS job was cancelled during runner initialization before any step ran; this was not a test failure. Only that cancelled job was rerun. On retry, macOS completed setup, installed the pinned Aider CLI, passed launcher tests and passed the full five-client protocol mock. The retry completed successfully without rerunning the already-green Linux or Windows jobs.
