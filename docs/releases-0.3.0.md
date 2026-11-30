# Shadow Gateway 0.3.0

## Provider compatibility

- Add Inflection Pi 3.0 (`shadow-inflection-pi`) and Pi 3.1 Preview (`shadow-inflection-pi-31`) to the provider catalog.
- Reuse LiteLLM's existing OpenAI-compatible adapter at `https://api.inflection.ai/v1`; no provider-specific dependency or new protocol adapter is added.
- Both aliases share the private `INFLECTION_API_KEY`, require a funded Inflection workspace, remain manual-selection routes and are excluded from `shadow-auto` to avoid unexpected charges.
- Pi 3.1 tool calling is beta. The integration tests validate routing and request serialization with local mocks; they do not claim live account access, quota, price, service availability or model quality.

## Client and protocol compatibility

- Add deterministic cross-platform contract coverage for OpenCode 2.3.2, Claude Code 2.1.330, Cline 3.0.76, Continue CLI 1.5.47 and Aider 0.86.2.
- The five clients use isolated temporary homes/configurations and a mock API bound only to `127.0.0.1`; the tests verify model alias, dummy authentication, OpenAI Chat Completions / Anthropic Messages routing and streaming behavior.
- The five-client matrix passed on Ubuntu 24.04, Windows Server 2022 and macOS, with seven authenticated loopback requests per OS. This is protocol/client contract evidence, not live-provider or model-quality parity.
- Real local-Qwen tool-loop evidence remains separately scoped to the recorded Linux client/model combinations; this release does not claim that every provider/model/client combination was run live on every OS.

## Reliability and security included in this source line

- Core and optional-audio Python dependency installation uses hash-verified, wheel-only locks to avoid executing source-build hooks in supported installs.
- YAML object-construction payloads are rejected by regression tests, and the generated default configuration remains DB-less and does not enable Model Access Groups.
- Private configuration and credential reads, managed-runtime operations and the optional read-only `web-shadow` surface retain their symlink, permission, loopback, Host/Origin and secret-redaction protections.

## Provider terms and data boundaries

Inflection API usage requires the user's own funded workspace. Do not forward personal, sensitive or regulated data to the Pi API, and do not expose the Inflection API key or endpoint as a shared multi-user service. Provider pricing, availability, data handling, model licenses and terms remain independent of Shadow's MIT license; review each provider's current terms before use. Pi 3.1 tool calling remains a preview capability.

## Verification limits

The release checks use deterministic local mocks for provider route and client protocol contracts. No real Inflection credential or paid request was used as part of the integration. A passing mock does not verify live upstream authentication, model behavior, account eligibility, quota, pricing or quality.
