# Shadow Gateway 0.4.0 Beta 1

> **Pre-release:** `0.4.0-beta.1` is an early preview of the next development line, not the completed stable `0.4.0` release. Its functional base is the `0.3.0` feature set with the corrections and hardening listed below. Planned 0.4 scope is still incomplete.

## What changed since 0.3.0

### Security and runtime hardening

- Reject unsupported LiteLLM Model Access Groups and custom authentication configurations. Shadow remains a single-user, local gateway; database-backed multi-user authorization is not supported.
- Remove unsupported external callback, guardrail, provider-plugin and alerting integrations from accepted configurations.
- Disable LiteLLM's optional Have I Been Pwned password-check egress. Legacy configurations are normalized to `false`, and attempts to turn it on are rejected.
- Upgrade the pinned `semver` dependency to `3.1.3` following the security advisory.
- Continue using hash-verified, wheel-only Python dependency installation in supported setup paths.

### Reliability and local-model setup

- Fix Web Shadow shutdown/readiness ordering so shutdown handlers are registered before readiness is announced.
- Correct Ollama local-chat and NVIDIA/CUDA setup guidance, including the single-instance GPU workflow.
- Stabilize Windows and macOS CI execution around temporary environment cleanup and limited runner capacity.

### Verification and security evidence

- Expand and reconcile the Socket dependency-review ledger and source indexes. These records distinguish package capabilities and source locations from demonstrated runtime behavior.
- Preserve unresolved findings as **OPEN**. This beta does not claim a clean security scan, that every alert is a vulnerability, or that every alert has been remediated.
- The latest `main` candidate passed the dependency audit, release-candidate gates, Linux/Windows/macOS terminal workflows, five-client compatibility E2E, and provider/protocol E2E.

## Scope and known limitations

- This is a beta build based on the 0.3.0 product surface, not a feature-complete 0.4.0.
- The supported topology remains a local, single-user gateway bound to loopback. Do not expose the administrative master key or gateway port as a shared public service.
- Provider and client contract checks use deterministic local mocks. They do not prove live provider authentication, account eligibility, quota, price, model quality, or behavior for every model/client combination.
- Socket review is still in progress; documented source context is not equivalent to closing an alert or proving that a code path executes.

## Package and channel

- npm package: `shadow-gateway@0.4.0-beta.1`
- Git tag: `v0.4.0-beta.1`
- This is a prerelease. It must not replace the stable npm `latest` channel (`0.3.0`) automatically.
- Publication is staged through GitHub Actions Trusted Publishing. A maintainer must inspect and approve the staged package on npm with 2FA before it becomes available in the registry.
