# Shadow roadmap

The release goal is a dependable, terminal-first gateway before adding a web interface. The web experience remains the final planned delivery in the 1.0.0 milestone, not a reason to rush reliability work. The current published release is `shadow-gateway@0.3.0` (published 2026-11-30; npm `latest=0.3.0`); the **immediate next release line is `0.4.x`**, focused on reliability and security. `0.1.9` and `0.2.0` are historical baselines. `1.0.0` is the later stable milestone, not the next release. The user-set target for `shadow-gateway@1.0.0` is **2026-12-15 at 18:00 BRT (UTC-03:00)**. This is an aggressive delivery deadline; the release gate below remains mandatory and must not be waived to hit the clock.

## Current execution snapshot — 2026-12-01

- **Published baseline:** `shadow-gateway@0.3.0`, published 2026-11-30 at 03:42:44.417 UTC; npm `latest=0.3.0`. Tag `v0.3.0` points to `5776bb9a978cda519e9d43041f8da53c3ff9643a`.
- **Published release — `0.3.0` compatibility (complete):** the merged main catalog now exposes 14 model routes across 12 LiteLLM adapter types, including Inflection Pi 3.0 and Pi 3.1 Preview through the existing OpenAI-compatible adapter. All 14 routes resolve against exact LiteLLM 1.111.0 and pass loopback-only text and function-tool serialization mocks (14/14 each); eight provider policy tests pass. OpenAI Chat Completions / Anthropic Messages cross-protocol text bridges pass all four combinations, and both native streaming tool-call delta tests pass with partial-JSON reassembly. The five-client contract harness (OpenCode 2.3.2, Claude Code 2.1.330, Cline 3.0.76, Continue CLI 1.5.47 and Aider 0.86.2) passes 5/5 clients on Ubuntu 24.04, Windows Server 2022 and macOS, with seven authenticated loopback requests per OS in Actions run `46342234807`. This proves client/protocol/auth/streaming contracts, not live-provider availability or model-quality parity; local-Qwen tool loops remain separately documented and Linux-only.
- **0.4.x security:** PRs #24 and #26–#29 hardened config preservation, atomic/private YAML writes, symlink/hard-link-safe managed-runtime operations, private config reads/execution and the loopback-only web dashboard. PR #32 (`749cb0f`) added hash-verified wheel-only installs for the core and optional-audio locks and exact-version YAML loader tests; PR #37 (`3a8865f`) merged the runtime guard against unsupported LiteLLM database/model-access-group authorization; the current hardening also blocks `general_settings.custom_auth`, which overrides LiteLLM’s normal API-key auth callback. PR #40 merged the dependency-scope cleanup. The current post-trim Socket scan `9ee03f2d-2917-439d-a129-820843f7f7a9` has 2,770 raw package records, 116 package identities, 8,127 alert occurrences and 911 stable alert keys: 47 potential-vulnerability, 322 AI/security (288 anomaly + 34 security), 57 license and 485 other behavior/capability signals. Reconciliation against the historical 956-key scan found 45 IDs removed and zero new IDs. All 911 current rows remain `OPEN` and carry organization-policy `ignore`, which is suppression, not remediation; the active review queue is `docs/project/socket-alert-register-2026-11-30.csv`. The historical 8/35/10 dashboard screenshot still lacks matching scan/query metadata and is not reconciled. The 47 current potential-vulnerability IDs now have an exact-key source/call-path crosswalk (`docs/project/socket-potential-vulnerability-dispositions-2026-11-30.csv`); the upstream source risks are documented with the supported wheel-only and SafeLoader boundaries, not relabeled as false positives. The 34 `gptSecurity` IDs now have a per-key source/reachability crosswalk (`docs/project/socket-gpt-security-dispositions-2026-11-30.csv`), including a new startup guard against the LiteLLM custom-auth bypass sample; the 288 `gptAnomaly` IDs now also have an individual source/reachability crosswalk (`docs/project/socket-gpt-anomaly-dispositions-2026-12-01.csv`): 288 unique keys, 82 exact evidence fingerprints, 25 packages and 288/288 flagged source paths resolved against versioned artifacts. The source review preserves the Socket `low` severity and nested `medium` risk discrepancy, flags the residual Hugging Face CLI skill path traversal, and does not close any raw alert. The remaining 485 other behavior/capability IDs and 57 license IDs still require evidence-level review. The 1.0.0 security gate remains blocked pending full disposition, exact artifact/license review and a comparable post-mitigation scan. Repository hygiene is one branch (`main`) and no open PRs; PR #40, #41 and #42 are merged. Latest `main` hardening replaces the bundled LiteLLM admin UI with a private empty asset tree, blocks unsupported callbacks/provider hooks, strips Botocore plugin environment and rejects case-insensitive YAML attempts to restore it, disables Xet in the LiteLLM child and rejects YAML attempts to re-enable it, and includes individual Socket crosswalks for the 288 gptAnomaly keys, 57 license keys and 7 installScripts keys. The installScripts mitigation applies only to the supported hash-verified wheel-only installer; upstream source-build hooks and raw Socket IDs remain open. The preceding main run passed Linux, Windows, macOS and provider/protocol E2E, and later passed client E2E; dependency audit and release gates exposed `semver==3.1.2` / CVE-2026-140095. The current main follow-up raises the minimum and locked version to `3.1.3` with refreshed hashes, updates the notice inventory and preserves the historical Socket row as OPEN; it adds no scanner suppression. See `docs/project/DEPENDENCY-SECURITY-AUDIT-2026-12-01.md`. The dependency audit and release-gates workflows passed on the semver-patched commit `167b599` and passed again on documentation follow-up `668ded1`; the patched `3.1.3` lock is remotely verified. The 177 `urlStrings` IDs now have a per-key inventory in `socket-urlstrings-dispositions-2026-12-01.csv` (8,829 URL strings, 1,566 distinct host strings, no source locations in the export); these are static strings, not proof of outbound connections. The 54 `networkAccess` and 24 `envVars` IDs also have an exact-key inventory; only 17 network and 11 env records have file paths, and the export has no source snippets, so all remain OPEN. The 17 located network paths have a preliminary upstream source-context sidecar, with five source-line mismatches explicitly held open and no alert cleared. No npm release version or tag is changed.
- **0.9.0 web candidate:** PR #16 delivered the optional read-only `web-shadow` MVP; PR #22 added the real installed-tarball smoke; PR #29 completed explicit tests for loopback binding against host-related environment variables and shutdown/port-release semantics across POSIX and Windows. PR #29 merged as `962ba0b`; issue #11 is closed. The UI exposes only local Gateway/Ollama health and filtered aliases, rejects hostile Host/Origin and write methods, uses local static assets and security headers, and does not include HUB, Skills or MCP catalogues. The 1.0.0 dashboard remains status-only; write/admin controls require a separate authenticated CSRF-safe design review.
- **Latest release CI:** tag `v0.3.0` was verified in [workflow run `46348370948`](https://github.com/Ninja7z/shadow/actions/runs/46348370948): all full release gates passed, then the OIDC `npm stage publish` job completed successfully. The user approved the candidate in npm. The live registry now reports `shadow-gateway@0.3.0` and `latest=0.3.0`; the published tarball SHA-1 matches the staged artifact (`d2748bbd6e2cb0790633656dcccf7d17f9b8b36f`).
- **1.0.0 release pipeline:** PR #23 merged reusable `.github/workflows/release-gates.yml`, triggered on PR/main and called again by the tag-only `.github/workflows/publish.yml`. It verifies tag/package-version identity, repeats npm/Python security audits, notice coverage, all test suites, the 12-provider + OpenAI/Anthropic streaming matrix, config validation and actual tarball/CLI/doctor/web install checks before staging the exact tarball; public npm publication and dist-tag mutation are not automated and require the user's explicit approval at that moment.

## Immediate next release line — `shadow-gateway@0.4.x`

`0.3.0` is published and its compatibility objective is complete. The next line is `0.4.x`, focused on reducing reliability/security risk before the `0.5.x` terminal/package freeze. Keep the product boundary Gateway-only and terminal-first.

**0.4.x objective:** make the supported configuration boundary fail safely, close known configuration/authorization footguns, improve diagnostics and dependency triage, and extend deterministic recovery/security tests. Do not jump to web features or imply multi-user support that is not validated.

**First hardening item — LiteLLM Model Access Groups (merged):** the exact PyPI sources for LiteLLM `1.111.0` and `1.111.1` were compared. `litellm/rust/crates/router-core/src/access.rs` is unchanged for the relevant filter, which returns the original deployments when the intersection of allowed and configured groups is empty. The patch update does not fix the conditional fail-open. PR #37 merged the runtime guard: `shadow validate` and `shadow start` reject `DATABASE_URL`/`database_url` and any non-empty `model_info.access_groups`, with secret-safe output. Its 16/16 CI checks passed. Do not enable database-backed virtual keys, teams, group-restricted deployments or custom-auth callbacks until an upstream fail-closed design is verified and Shadow adds dedicated authorization E2E coverage.

**0.4.x exit evidence:**

- Runtime validation blocks unsupported database/group authorization before LiteLLM launches and does not print database URLs or credentials.
- English and Portuguese user guides clearly describe single-user/local-only support and remove premature PostgreSQL virtual-key instructions.
- Socket finding-level triage remains explicit; organization `ignore` actions are not treated as remediation, and dashboard/export count discrepancies remain open until reconciled.
- Full Node/Python regression suites, dependency audits, third-party notice validation, provider compatibility tests, clean tarball installation and cross-platform CI pass.
- The 1.0.0 gate remains blocked by unresolved Socket evidence gaps; no aggregate-only false-positive claims.

The current hardening checkpoint is Dec 3–5, 2026. If a mandatory security or reliability gate remains open, report it and move the checkpoint rather than shipping unsupported behavior.

## Before 1.0.0

1. **Foundation:** reproducible installation, pinned dependencies, configuration and CLI onboarding.
2. **Reliability:** interrupted-install recovery, clean managed-runtime rebuilds, update rollback, health checks and safe diagnostics.
3. **Security:** credential handling, filesystem permissions, process boundaries and supply-chain controls.
4. **Compatibility:** Linux, Windows and macOS validation, supported Node/Python versions, providers and client integrations.
5. **Web interface:** optional local interface started by `web-shadow`, with the terminal remaining fully supported.

## 1.0.0 delivery schedule — deadline 2026-12-15 18:00 BRT

This schedule is the active execution plan. Dates are checkpoints, not permission to ship known regressions. If a release gate is not met, report the blocker immediately rather than publishing an unsafe build.

| Window (BRT) | Target | Exit evidence |
| --- | --- | --- |
| Nov 30–Dec 2 | **`0.3.0` published**: provider/client compatibility | COMPLETE: tag `v0.3.0`, all release gates green, OIDC staging successful, user-approved npm publication, `latest=0.3.0`, and published tarball checksum verified. |
| Dec 3–5 | 0.4.x reliability and security | Structured diagnostics, dependency/CVE triage, redaction, recovery and supply-chain review. PRs #24 and #26–#29 plus #32 close demonstrated config-loss, managed-runtime traversal, private-file read/execute and dependency source-build gaps. Finish individual Socket AI/security disposition and reconcile dashboard/export counts before the stable tag. |
| Dec 6–8 | `0.5.x` terminal and packaging freeze | Clean install/update/rollback on supported OSes; stable CLI contracts; complete bilingual docs; npm tarball smoke. |
| Dec 9–12 | `0.9.0` web interface candidate | Stabilize and visually review the delivered optional `web-shadow` UI; repeat installed npm tarball checks and verify loopback, Host/Origin, read-only routes, CSP, secret filtering and terminal-only operation. |
| Dec 13–14 | `1.0.0-rc` | Full regression and cross-platform CI; license/third-party notice review; clean tarball install; no unresolved critical/high security issue. |
| Dec 15, by 18:00 | `1.0.0` | Complete the stable release candidate only after every gate passes. Public npm publication requires the user's explicit approval at that moment; pause for any mandatory npm/2FA/platform confirmation. |

### 1.0.0 release gates

- The existing terminal CLI, managed runtime, rollback/recovery and provider configuration continue to work without the web interface.
- `web-shadow` is optional, local-first and binds to loopback by default. No remote exposure, bundled skills, HUB, MCP catalogue, or agent orchestration is part of the Gateway release.
- OpenAI-compatible API remains the primary compatibility target; Anthropic Messages is second; other provider adapters are tested and documented with their own independent service terms.
- Authentication, secret handling, log/report redaction, filesystem permissions and process lifecycle receive explicit regression tests.
- Third-party licenses and notices match the exact shipped artifact. MIT applies to Shadow-owned Gateway code only; it does not grant commercial rights to any provider, model, SDK or service.
- Linux, Windows and macOS CI passes on the supported Node matrix; clean npm tarball installation and read-only diagnostics pass on supported platforms.
- No unresolved critical/high security finding, known data-loss defect, or release-blocking regression. Lower-severity findings are documented with impact and disposition.
- The user has delegated project execution and release preparation. Public npm publication and dist-tag changes require the user's explicit approval at that moment; pause for mandatory npm, 2FA, or platform confirmation.

## Planned version path

These are release targets, not promises or already-published versions. Version numbers track product maturity; they do not map one-to-one to phase numbers. Keep the Gateway terminal-first and do not bundle skills, MCP servers, agent tools, or unrelated runtime features into it.

| Version target | Purpose | Relationship to the roadmap |
| --- | --- | --- |
| `0.1.x` | Previous published line. | Historical baseline; 0.1.9 remains subject to the license bundled in that older artifact. |
| `0.2.0` | First compatibility milestone. | PUBLISHED 2026-11-28. Phase 4 baseline closed: repeatable smoke tests, documented protocol/client support, clean tarball install, green Linux/Windows/macOS CI, MIT license for Gateway code, and hash-locked public LiteLLM proxy runtime without proprietary Enterprise components. Commercial use of Shadow Gateway code is permitted by MIT; each connected provider retains its own terms and permissions. No web interface. |
| `0.3.0` | Provider/client compatibility milestone. | PUBLISHED 2026-11-30. Tag `v0.3.0`; all release gates and staged publish completed, npm `latest=0.3.0`; artifact SHA-1 verified. The five-client mock E2E passes 5/5 on Ubuntu 24.04, Windows Server 2022 and macOS; 14 provider routes/12 adapter types and OpenAI/Anthropic protocol checks are covered by deterministic loopback mocks. Live-provider/model parity is not implied. |
| **`0.4.x` (next)** | Consolidate reliability, recovery, diagnostics, security and supply-chain hardening. | Dec 3–5 checkpoint. First active item: enforce the single-user/local-only boundary by blocking DB-backed virtual-key/team authorization and non-empty `model_info.access_groups` until LiteLLM ships a verified fail-closed fix and Shadow adds dedicated authorization E2E tests. Continue Socket finding-level review, recovery tests, diagnostics/redaction and dependency triage. |

| `0.5.x` | Stabilize the terminal-first experience, installation/update paths, documentation, package contents and full regression coverage. | Dec 6–8 checkpoint; pre-1.0 release-readiness line. |
| `0.9.0` | Web interface release candidate. | Dec 9–12; optional local-only `web-shadow` candidate. |
| `1.0.0` | First stable release that delivers the optional local `web-shadow` interface while preserving full terminal functionality. | Target: Dec 15, 2026 at 18:00 BRT, subject to every release gate above. |

The 0.3.0 evidence gate is closed. The tagged release workflow passed every security, runtime, provider, protocol and actual-tarball install gate; the OIDC staging workflow completed, the user approved publication, and registry `latest` now points to 0.3.0. The five-client deterministic contract matrix passes 5/5 across Ubuntu, Windows and macOS; real local-Qwen tool-loop evidence remains separately scoped to recorded Linux combinations. The 0.3.0 mock-contract matrix closes the earlier Windows/macOS client E2E gap without claiming live provider/model parity. The stable web launch remains targeted at 1.0.0. Project execution and release preparation are delegated. Public npm publication and dist-tag changes still require the user's explicit approval at that moment.

## 1.x after the 1.0.0 launch

After the complete 1.0.0 release, work shifts to maintenance and incremental evolution: bug and security fixes, reliability and performance improvements, compatibility updates, new provider/client integrations, and improvements to both terminal and web experiences. No major feature phase is allowed to compromise the stability of existing installations.

## Installation recovery contract

- A failed or interrupted managed-runtime installation is retried from a clean, hash-verified dependency environment.
- The reset boundary is limited to Shadow-owned runtime artifacts.
- `.env`, local configuration, user data, Ollama installations/models, and shared caches are never part of automatic cleanup.
- The CLI records an installation-state marker so a later invocation can recognize an interrupted operation.
- Manual `reinstall` requires confirmation and follows the same narrow cleanup boundary.

## Community and growth

The community goal is 1,000 GitHub stars during the five months beginning on the public release date of `shadow-gateway@0.2.0`. This is an ambitious target, not a guarantee. The launch baseline and ethical growth plan are documented in [`docs/project/GROWTH-PLAN-1000-STARS.md`](docs/project/GROWTH-PLAN-1000-STARS.md). The project handoff for future development sessions is [`docs/project/HANDOFF-2026-11-26.md`](docs/project/HANDOFF-2026-11-26.md).
