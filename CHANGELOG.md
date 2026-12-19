# Changelog

All notable changes to Shadow Gateway are documented here. Entries summarize user-visible changes by published package version; security-review evidence is not presented as a resolved vulnerability unless the code change actually removes or blocks the affected path.

## [Unreleased]

Changes made after the latest published version will be collected here. Before each release, move the relevant entries into a new version section and keep the package version, Git tag, release notes, and this file aligned.

## [0.4.2] - 2026-12-18

### Security

- Replace the vulnerable `orjson` runtime dependency with hash-pinned `meteorjson` 3.13.0 and update the open-source LiteLLM runtime and proxy to 1.114.1. This removes the dependency affected by PYSEC-2026-4403 through PYSEC-2026-4406.
- Remove the retired `orjson` package when refreshing an existing managed environment, without removing optional audio dependencies or changing local configuration.
- Keep Cline fixed at the tested version in client compatibility CI by disabling its background self-update in the isolated test environment.

## [0.4.1] - 2026-12-02

### Scope and packaging

- Restore the terminal-only CLI and package surface for the 0.4.x release line.

## [0.4.0] - 2026-12-02

### Security and stability

- Add an ASGI request boundary in front of LiteLLM: reject multipart uploads before the parser, reject compressed request bodies, cap JSON/request bodies at 32 MiB and 8,192 chunks, coalesce buffered input, and bound concurrent request processing. This keeps file-upload/parser endpoints outside Shadow's supported local gateway surface while preserving JSON inference and streamed responses.
- Validate `Content-Length` as decimal ASCII digits (with only outer HTTP whitespace), reject duplicate length headers, and reject signs, underscores, embedded whitespace and oversized decimal strings before integer conversion.
- Bound optional ASGI request trailers to 16 messages, 128 fields per message and 64 KiB total; enforce body/trailer state ordering, validate ASGI completion flags and reject malformed frames instead of buffering them.
- Block LiteLLM file, batch and skill resource routes before authentication or provider routing, including provider-prefixed paths; keep the unauthenticated public Agent Skills index disabled in generated and legacy configs.
- Reject LiteLLM's top-level custom guardrail configuration and block guardrail administration/test routes, including the custom-code execution test endpoint.
- Keep LiteLLM's MCP, OAuth, agent/A2A, vector-store, policy, tool-management and Realtime WebSocket APIs outside the Gateway; reject their corresponding configuration, leaving the separate Shadow MCP Hub unaffected.
- Remove the unpinned network `pip` self-upgrade from the no-`uv` fallback; bootstrap pip from Python's bundled `ensurepip` wheel before the hash-verified, wheel-only runtime install.
- Pin CI bootstrap tooling to the same uv version as the installer and the exact PyYAML version in the runtime lock; pin the staged publisher to npm CLI 12.2.3 and disable install scripts for the CLI bootstrap.
- Pin the Python dependency-audit tool to pip-audit 2.10.1 in both security and release gates.
- Record all 203 execution-related Socket findings without source locations as unresolved per-key evidence gaps; preserve their original OPEN status.
- Add a release-tarball gate that rejects bundled Python wheels, native libraries and dependency directories; enrich the 57 license alerts with exact artifact license-file evidence without claiming legal clearance.
- Validate all GitHub Actions workflow YAML files in the Python test suite and keep bootstrap commands in block scalars so option strings containing colons cannot invalidate a workflow.
- Align all workflows on the reviewed Actions v6 runtime, pin each action to its immutable commit SHA, and enable weekly Dependabot PRs for Actions/npm; no automatic merge is configured.
- Launch LiteLLM through the Shadow runner so the request boundary is applied consistently to the normal Uvicorn app and worker app.

### Release and verification

- Pass 249 Python tests and 105 Node tests; dependency and release gates pass on the stable candidate baseline.
- Validate the installed npm tarball and reject bundled Python wheels, native libraries, virtual environments and dependency directories.
- Preserve the Socket audit trail: unresolved evidence gaps remain open and are documented; this release does not claim a clean scan.

## [0.4.0-beta.1] - 2026-12-01

> Beta preview of the next development line. This is the corrected and hardened 0.3.0 feature base, not a feature-complete stable 0.4.0.

### Security

- Reject unsupported LiteLLM Model Access Groups and custom-auth configurations that do not match Shadow's single-user, master-key deployment model.
- Block unsupported external callbacks, guardrails, provider plugins, and alerting integrations from being enabled through Shadow configuration.
- Disable LiteLLM's optional Have I Been Pwned password-check request. Legacy configurations are normalized to `false`; re-enabling the unsupported path is rejected.
- Upgrade the pinned `semver` dependency to `3.1.3` after the upstream security advisory.
- Keep supported Python installation paths wheel-only and hash-verified to avoid running dependency source-build hooks during normal setup.
- Expand the Socket evidence register and source indexes. Findings without enough source evidence remain open; this release does not claim that the Socket scan is clean or that all alerts are vulnerabilities.

### Reliability and local models

- Correct Ollama local-chat and NVIDIA/CUDA setup paths and document the verified single-instance GPU arrangement.
- Improve Windows and macOS CI reliability around temporary environment cleanup and limited runner capacity.

### Release and verification

- Add five-client compatibility E2E coverage across Linux, Windows, and macOS, alongside provider/protocol checks.
- Route npm prereleases to the `beta` dist-tag while preserving the stable `latest` channel.
- Keep the stable npm channel on `0.3.0`; this beta is published separately as `0.4.0-beta.1`.

## [0.3.0] - 2026-11-30

### Security and installation

- Harden private configuration reads, runtime execution, and installer path handling, including symlink rejection and preservation of the lexical Python install root.
- Use hash-verified, wheel-only Python dependency installation in supported setup flows.
- Add npm/Python dependency audits and third-party license-notice inventory checks.

- Add secret-safe JSON diagnostics through `doctor` and document the path toward the 1.0.0 release.

### Providers and client compatibility

- Validate the provider catalog against the pinned LiteLLM adapter set and exercise 12 adapter types with offline protocol tests.
- Add streaming tool-call bridge coverage for OpenAI and Anthropic protocols.
- Add Inflection Pi 3.0 and 3.1 Preview to the provider catalog.
- Add five-client CLI compatibility E2E coverage across Linux, Windows, and macOS.

## [0.2.0] - 2026-11-28

### Protocols and providers

- Expand OpenAI Chat Completions, OpenAI Responses, and Anthropic Messages compatibility, including streaming and tool-call round trips.
- Preserve parallel tool-call indexes and stateless Responses tool-call state across protocol bridges.
- Validate provider behavior across the supported adapter catalog and add offline compatibility coverage for OpenAI and Anthropic authentication and streams.
- Improve Ollama adapter guidance and diagnostics for legacy chat-adapter behavior.

### Runtime and reliability

- Upgrade the LiteLLM runtime and move audio-related dependencies into an optional extra rather than the default runtime.
- Roll back the global CLI update when a runtime update fails, avoiding a partially updated installation.
- Improve the commercial/runtime packaging boundary and third-party license inventory.

## [0.1.9] - 2026-11-26

- Include CLI update notices in the community commands so update information is also available from those entry points.

## [0.1.8] - 2026-11-26

- Add community CLI commands for repository and feedback/help workflows.
- Add CLI update notices so installed users can discover newer package versions.

## [0.1.7] - 2026-11-26

- Improve model discovery diagnostics for deployments that do not use a database.
- Add structured community issue templates and bilingual contribution guidance.

## [0.1.6] - 2026-11-24

- Improve Windows support for terminal installation: discover PowerShell 7 in standard locations and prefer it for the `uv` bootstrap.
- Add Windows CI coverage and checks for private dotenv ACLs and managed Python provisioning.

## [0.1.5] - 2026-11-24

- Use the Ollama chat adapter and disable default reasoning for the default local-model path.

## [0.1.4] - 2026-11-24

- Preserve the selected Ollama model when the installer refreshes its model list.

## [0.1.3] - 2026-11-24

- Isolate the managed Python environment and select from Ollama models already installed locally.

## [0.1.2] - 2026-11-24

- Avoid collisions with an existing `shadow` command by using the package's dedicated CLI command name.

## [0.1.1] - 2026-11-24

- Prepare the npm Trusted Publishing/OIDC staged-release flow and document the release process.

## [0.1.0] - 2026-11-24

- Initial npm release of the Shadow Gateway installer and interactive terminal onboarding.
- Package the unified LiteLLM gateway setup, local Ollama path, provider configuration examples, and client/MCP integration guidance.
