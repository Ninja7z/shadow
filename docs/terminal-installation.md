# Terminal installation (npm)

Shadow is distributed as an npm package with an interactive terminal installer. It prepares the gateway and guides the entire setup in the terminal. The optional local web interface is a future project and is not part of this installation.

## Requirements

- Node.js 20.12+ and npm (required to run npx).
- Internet access while uv, Python and gateway dependencies are installed.
- Linux, macOS or Windows on x64/ARM64.

Python and uv do not need to be installed in advance. Runtime dependencies are pinned in a cross-platform lockfile with package hashes, so fresh installs and upgrades use the same tested dependency set. The installer provisions uv and a managed Python 3.12 runtime in the user's space, without reusing an activated virtual environment from another project. Ollama is optional; the installer detects it through its local HTTP API and asks before downloading a large model.

## First installation

```bash
npx shadow-gateway
```

The assistant:

1. Detects the operating system, architecture and existing installation.
2. Installs uv in the Shadow directory when missing.
3. Provisions Python 3.12 with uv when missing.
4. Creates a private virtual environment and installs LiteLLM and gateway dependencies.
5. Generates the local master key and starter configuration.
6. Asks whether you want Ollama, remote providers or both.
7. Lets you configure catalog providers and custom endpoints.
8. Validates the configuration and shows how to start the gateway.
9. Offers to install the permanent global `shadow-gateway` command through npm.
10. Shows the GitHub star and feedback links.

Provider keys are requested through hidden prompts and saved only in the private `.env` file.

On Windows, use the `.cmd` launchers in PowerShell. This avoids PowerShell execution-policy issues with npm's `.ps1` shims:

```powershell
npx.cmd shadow-gateway

# After setup, if you installed the global command:
shadow-gateway.cmd start
shadow-gateway.cmd status
shadow-gateway.cmd doctor

# Without a global installation:
npx.cmd shadow-gateway start
```

Node.js installs the npm command shims. The Shadow installer downloads its own `uv.exe` and managed Python 3.12 when they are missing; a separate Python installation is not required.

## After installation

If you accepted the global CLI install:

```bash
shadow-gateway start
shadow-gateway status
shadow-gateway doctor
shadow-gateway provider add
shadow-gateway provider list
shadow-gateway provider refresh
shadow-gateway clients
shadow-gateway update
```

To run without a global installation:

```bash
npx shadow-gateway start
npx shadow-gateway status
npx shadow-gateway doctor
npx shadow-gateway provider add
```

`start` keeps the gateway in the foreground. Press Ctrl+C to stop it.

## Where files live

By default, the runtime and installation data live in `~/.shadow` (also on Windows, under the user's home directory). Set `SHADOW_HOME` before launching the installer to choose another location.

Package updates synchronize only Shadow-managed files. The installer preserves `.env`, `.venv`, `config/shadow.yaml` and `config/providers.local.yaml`, including your credentials and personal choices.

## Ollama and local models

Ollama is optional, not a gateway requirement. If it is missing, the assistant offers the official installer for the current platform. If it is already running, the installer reads its local model catalog and lets you select an installed chat model for `shadow-local` and `shadow-auto`. Embedding/reranking models are not offered as chat models. Local chat routes use LiteLLM's `ollama_chat/` adapter and disable reasoning by default (`think: false`) so both normal replies and tool calls return a final answer. Their per-model timeout is 240 seconds so a cold Qwen load can complete before the request is cancelled.

### CUDA GPU backend on Linux

If Ollama's automatic GPU discovery times out, but the NVIDIA driver and bundled CUDA runner are present, force the exact installed CUDA library (for example, `cuda_v13`). Ollama documents `OLLAMA_LLM_LIBRARY` as the override for bypassing backend autodetection. Confirm the library directory exists under `/usr/local/lib/ollama/` before selecting it.

For a system-managed Ollama service, add `OLLAMA_LLM_LIBRARY=cuda_v13` to its systemd service environment, reload systemd, and restart Ollama. On a user-managed service, set the same variable in that service's unit. Restrict the device with `CUDA_VISIBLE_DEVICES=0` only when the intended NVIDIA GPU is device 0.

Q8 KV cache requires Flash Attention in the tested llama.cpp runner. Keep `OLLAMA_FLASH_ATTENTION=1` when using `OLLAMA_KV_CACHE_TYPE=q8_0`. Shadow's local chat route uses a 240-second timeout for cold model startup. Confirm `ollama ps` reports GPU usage and run a tool-call check before treating acceleration as active.

**Run only one Ollama server instance at a time.** The standard Ollama service normally listens on `127.0.0.1:11434`; keep `shadow-local`, `shadow-auto`, and `router-local` pointed at that same active endpoint. Do not start a second server on another port (for example, `11435`) to obtain CUDA while the first instance is still loading the same model: both processes can compete for VRAM and RAM, causing partial CPU offload or model-load failures. If a custom instance is required, stop/disable the previous instance first, configure the single intended service, and update every local route to the selected endpoint. Do not modify the system systemd unit unless elevated configuration is genuinely required; prefer configuring the service that is already active. After restart, verify `curl http://127.0.0.1:11434/api/version`, `ollama ps`, and a real inference request through Shadow's local endpoint. Gateway HTTP health alone does not prove model inference or CUDA acceleration.

 Embedding routes should continue to use `ollama/`. If no chat model exists, the assistant may offer to download `llama3.2:3b`; the transfer starts only after explicit confirmation. Ollama detection uses the local HTTP API and the model's declared capabilities (with a name-based fallback for older servers), so embedding-only models are never offered as chat models. The web status and doctor count chat-capable models rather than every installed blob. A running system service is detected through HTTP even when the CLI binary is not on the current user's PATH.

## Audio and codec dependency

LiteLLM 1.111.0 loads `soundfile` lazily only when audio/transcription processing needs it. The standard Shadow setup therefore omits audio packages and keeps the core runtime free of the bundled LGPL codec libraries. To opt into audio support, install the separate, hash-locked audio set into the managed Python environment:

```bash
# Linux / macOS
~/.shadow/bin/uv pip install --python ~/.shadow/.venv/bin/python --require-hashes --only-binary=:all: -r ~/.shadow/requirements-audio.lock

# Windows PowerShell
& "$HOME\.shadow\bin\uv.exe" pip install --python "$HOME\.shadow\.venv\Scripts\python.exe" --require-hashes --only-binary=:all: -r "$HOME\.shadow\requirements-audio.lock"
```

The audio set adds `numpy` and `soundfile` (plus any shared pinned dependencies). The wheel-only constraint is intentional: it prevents NumPy source-build hooks from running during the supported audio install. If a matching wheel is unavailable for your platform, stop rather than falling back to a source build. Replace `~/.shadow` in these commands with your configured `SHADOW_HOME` path when it differs. The Linux `soundfile` wheel bundles LGPL/BSD codec components; review `THIRD_PARTY_NOTICES.md` and satisfy the applicable license conditions before redistributing an audio-enabled runtime. Reapply this optional lock after a clean runtime rebuild if audio support is still required.

## Diagnostics

```bash
shadow-gateway doctor
shadow-gateway doctor --json
shadow-gateway status
shadow-gateway web-shadow
```

- `doctor` performs a read-only diagnosis: runtime manifest, isolated Python and LiteLLM executables, private master key, YAML model aliases and POSIX secret-file permissions. It does not silently install or modify files while diagnosing.
- `doctor --json` emits schema version 1 with stable check IDs, `ok`/`warning`/`error` status, Gateway liveness and optional Ollama availability. Exit code is `0` for `ok` or `warning`, and `1` for `error`. The report never includes API keys, `.env` values, URL credentials, query strings or local installation paths.
- `setup` is the repair path. It synchronizes managed runtime files and dependencies while preserving `.env`, `config/shadow.yaml` and `config/providers.local.yaml`. An existing gateway config is not regenerated implicitly; run `refresh` when you explicitly want to rebuild it from `.env` and local provider metadata.
- `status` queries the health endpoint and model catalog. If DB-less LiteLLM blocks authenticated catalog discovery, it falls back to aliases in the local config and explains how to enter them manually.
- `web-shadow` starts an optional read-only dashboard on `http://127.0.0.1:4173`. It always binds to loopback, rejects unexpected Host/Origin headers, and exposes only Gateway liveness, Ollama availability/model count, and configured alias names. It never returns credentials or raw configuration. Stop it with Ctrl+C.
- `provider add` registers an OpenAI-compatible or Anthropic Messages custom API.
- `provider refresh` regenerates the gateway configuration.
- Doctor warns when a local chat alias (for example `shadow-local`, `shadow-auto` or `router-local`) still uses LiteLLM's legacy `ollama/` adapter. Local chat and tool calling should use `ollama_chat/`; keep `ollama/` for embeddings and reranking. Doctor is read-only and never rewrites the user's configuration.

## Security

- The master key is generated locally and never printed in the terminal.
- Upstream credentials stay in the private `.env` file with restricted permissions.
- The gateway binds to `127.0.0.1` by default.
- Do not share the administrative master key with untrusted clients or machines.
- Remote providers remain subject to the quotas, terms, prices and privacy policies of your own accounts.

The terminal remains the primary interface and works without the web dashboard. `web-shadow` is optional, read-only and restricted to `127.0.0.1`; it is not Shadow HUB and does not add Skills, tools or an MCP catalogue to the Gateway.


### Clean reinstall and interrupted setup recovery

If a setup is interrupted or the managed Python environment fails its health check, the next Shadow CLI invocation automatically rebuilds the managed `.venv` from the hash-locked `requirements.lock`. The installer records an installation-state marker before rebuilding; if the process is interrupted again, the next run retries the clean rebuild.

The uv bootstrap download is streamed with a strict 4 MiB ceiling and checked against a version-pinned SHA-256 digest for the official Unix or Windows installer. A declared Content-Length above that limit is rejected before reading; chunked responses are stopped as soon as the streamed limit is crossed. The temporary file is flushed and atomically promoted only after the complete download. On POSIX, private permissions are applied only to regular files and directories verified inside the managed install root; symlinks are never followed for chmod, and Doctor reports non-regular/outside paths as a permissions problem.

External installer execution is bounded by timeouts. If a command times out or is cancelled, Shadow terminates its process tree (including child installers) before releasing the installation lock. The downloaded uv bootstrap script is written to a temporary `.part` file and promoted only after a complete, size-checked download. Abandoned `shadow-uv-*` temporary directories older than 24 hours are removed conservatively; recent directories, symlinks and unrelated temporary data are left untouched.

During an update, Shadow also preserves the previous runtime generation before replacing managed files. The previous `.venv` is moved into a same-filesystem rollback generation rather than duplicated, keeping disk usage low. If provisioning or validation fails, Shadow restores the previous runtime; if the process stops unexpectedly, the next invocation detects the transaction state, restores the previous generation and retries. An installation lock prevents concurrent Shadow installer/update operations from modifying the same installation. The rollback covers Shadow-managed runtime files and its private `uv` binary; `.env`, local provider settings, user configuration and user data remain outside the rollback boundary. Runtime installation, reset, uv bootstrap, backup, restore and lock handling refuse symlinked install roots, managed parent directories and managed file targets rather than following them. Runtime files, the manifest and transaction-state files are promoted from exclusive same-directory temporary files, so an interrupted copy does not leave a partially written destination.

Private environment and local YAML reads are restricted to regular files under the installation and reject symbolic-link roots, parent directories and final targets. Credential and YAML updates use owner-only, exclusive same-directory temporary files with atomic replacement. The managed Python and LiteLLM executables are checked before execution; the CLI, catalog, Status and Doctor refuse to read private configuration through symbolic links.

To request a clean rebuild manually, run `shadow-gateway reinstall` (or `npx shadow-gateway reinstall`). The command asks for confirmation and removes only the Shadow-managed `.venv` and installer cache. It preserves `.env`, local provider credentials, `config/`, user data, Ollama installations and models, and shared package caches.
