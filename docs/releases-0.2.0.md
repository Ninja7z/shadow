# Shadow Gateway 0.2.0

## Compatibility milestone

- Upgrade the public, hash-locked LiteLLM runtime to `1.111.0` and `litellm-proxy` to `1.111.0`.
- Keep proprietary LiteLLM Enterprise components and unrelated database extras out of the managed runtime.
- Move soundfile-based audio dependencies into an opt-in, separately hash-locked audio set. The default text gateway starts without installing the audio wheel; audio transcription remains an optional capability and is not covered by the text protocol smoke results.
- Retain OpenAI Chat Completions, OpenAI Responses, and Anthropic Messages as the gateway's client-facing protocol surfaces.

## Protocol and local model verification

The local Qwen 3.5 4B smoke suite passed all eight checks on an isolated LiteLLM 1.111.0 proxy, including liveness, model catalog, Chat tool calling (streaming and non-streaming), stateless Responses `function_call_output` continuation, and Anthropic Messages `tool_use` (streaming and non-streaming).

These results establish compatibility for the tested local Ollama route and protocol paths. They do not certify every provider, model, client version, audio endpoint, or remote service.

## Installer and recovery

- Verify the global CLI update path and managed runtime transaction together.
- On a simulated runtime-update failure after npm installs a newer CLI, restore both the prior CLI package and managed runtime.
- Preserve `.env`, local model/provider configuration, and user data during update and rollback.
- Keep normal setup reproducible through the universal hash-verified Python runtime lock.

## Platform validation

The GitHub Actions matrix passed on Ubuntu, Windows, and macOS with Node.js 20.12, 22, and 24 (9/9 jobs). This covers the repository's automated CLI, installer, and package checks on that matrix. It does not imply that every provider/client end-to-end combination was independently exercised on every operating system.

## Licensing and distribution

- Shadow Gateway source code is distributed under the MIT License.
- Provider credentials, upstream API terms, model licenses, and third-party runtime dependencies remain separate.
- The optional soundfile wheel and its bundled native codec libraries have their own BSD/LGPL notices. Review `THIRD_PARTY_NOTICES.md` and the licensing guide before redistributing the optional audio runtime.
- The previously published `0.1.9` npm artifact is not relicensed retroactively.

## Verification record

See the project handoff for the detailed test history. The release candidate must additionally pass the versioned `0.2.0` tarball installation and clean-prefix Doctor checks before a `v0.2.0` release tag is created.
