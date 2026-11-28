# Shadow Gateway 0.2.0

## Compatibility milestone

- Upgrade the public, hash-locked LiteLLM runtime to `1.111.0` and `litellm-proxy` to `1.111.0`.
- Keep proprietary LiteLLM Enterprise components and unrelated database extras out of the managed runtime.
- Move soundfile-based audio dependencies into an opt-in, separately hash-locked audio set. The default text gateway starts without installing the audio wheel; audio transcription remains an optional capability and is not covered by the text protocol smoke results.
- Retain OpenAI Chat Completions, OpenAI Responses, and Anthropic Messages as the gateway's client-facing protocol surfaces.

## Protocol and local model verification

The local Qwen 3.5 4B smoke suite passed all eight checks on an isolated LiteLLM 1.111.0 proxy, including liveness, model catalog, Chat tool calling (streaming and non-streaming), stateless Responses `function_call_output` continuation, and Anthropic Messages `tool_use` (streaming and non-streaming).

These results establish compatibility for the tested local Ollama route and protocol paths. They do not certify every provider, model, client version, audio endpoint, or remote service.

## Real client tool-loop validation

After the public candidate was staged, the published 0.2.0 runtime was exercised with a real local Ollama Qwen 3.5 4B model through isolated LiteLLM 1.111.0 proxies. Each client performed an actual tool call, received the tool result and completed the turn:

| Client | Version | Client-facing API | Result |
|---|---:|---|---|
| OpenCode | 2.3.2 | OpenAI Chat Completions | PASS |
| Claude Code | 2.1.330 | Anthropic Messages | PASS |
| Cline | 3.0.76 | OpenAI-compatible Chat Completions | PASS |
| Kilo Code CLI | 7.8.40 | OpenAI-compatible Chat Completions | PASS |

The runs used isolated temporary HOME/config/workspace directories and a harmless, explicitly limited echo tool command. Claude's stream-json recorded the tool_use and matching tool_result; Cline recorded run_commands success and verified completion; Kilo and OpenCode recorded the Bash/shell invocation and final assistant turn. These are Linux E2E results for one local model route, not blanket validation of every client/provider/model pair. Windows/macOS client E2E and broader provider/model coverage remain follow-up work for 0.3.x.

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

The release completed successfully:

- Git tag: v0.2.0, pointing to release commit 9da00d081793eff132e044c6723bfddf90f8215a.
- npm publication: shadow-gateway@0.2.0, published 2026-11-28 16:59:36.533 UTC; npm latest now points to 0.2.0.
- The staged package passed GitHub Actions with OIDC provenance; the staged artifact SHA-1 was 6fad19ad451e56d38bfcbf7deeca6b7917a88316.
- The actual versioned tarball was inspected and installed in a clean temporary npm prefix. The installed CLI reported 0.2.0; --help and read-only doctor passed. Checksums of the existing production .env and local configuration were unchanged.
- GitHub Actions passed 9/9 platform/Node jobs on the release candidate.

See the project handoff for the detailed test history and the explicit limits of local-model/client validation.
