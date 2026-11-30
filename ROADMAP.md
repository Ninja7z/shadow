# Shadow roadmap

The release goal is a dependable, terminal-first gateway before adding a web interface. The web experience remains the final planned delivery in the 1.0.0 milestone, not a reason to rush reliability work. The current published release is `shadow-gateway@0.2.0` (published 2026-11-28); the **immediate next release is `shadow-gateway@0.3.0`**. `0.1.9` is historical and is not the current baseline. `1.0.0` is the later stable milestone, not the next release. The user-set target for `shadow-gateway@1.0.0` is **2026-12-15 at 18:00 BRT (UTC-03:00)**. This is an aggressive delivery deadline; the release gate below remains mandatory and must not be waived to hit the clock.

## Current execution snapshot — 2026-11-29

- **Published baseline:** `shadow-gateway@0.2.0`. All progress and release planning start here; `0.1.9` is historical only.
- **Next release — `0.3.0` compatibility:** Continue CLI 1.5.47 now has exact-LiteLLM-1.111.0 real local-Qwen text and tool-loop evidence with the Qwen-specific `think: false` setting. Existing Linux evidence also covers OpenCode, Claude Code, Cline and Kilo tool loops, plus Aider file-edit E2E. PR #17 established the offline provider-catalog validator. The current catalog now has 14 model routes across 12 LiteLLM adapter types: the two new Inflection Pi variants reuse the OpenAI-compatible adapter. All 14 routes resolve against exact LiteLLM 1.111.0 and pass loopback-only text and function-tool mocks (14/14 each), with eight provider policy tests covering the paid/preview fallback rules; a disposable LiteLLM Proxy E2E verifies all four OpenAI Chat Completions / Anthropic Messages cross-protocol text combinations (4/4), plus native OpenAI and Anthropic streamed tool-call deltas with partial JSON reassembly (2/2). A new deterministic CLI contract harness (`tests/client_compat_e2e.py`) now exercises OpenCode 2.3.2, Claude Code 2.1.330, Cline 3.0.76, Continue CLI 1.5.47 and Aider 0.86.2 against a loopback-only mock: local Linux passes 5/5 clients and 7 authenticated requests across OpenAI Chat Completions and Anthropic Messages, including streamed output and Cline's `submit_and_exit` handshake. PR #34 completed the same harness on Ubuntu 24.04, Windows Server 2022 and macOS (workflow run `46337268895`): all five clients passed on each OS, with 7 authenticated loopback requests per platform and the Windows OpenCode helper process stopped before temporary-directory cleanup. This is contract coverage, not live model-quality evidence; upstream credential/model availability remains separate.
- **0.4.x security:** PRs #24 and #26–#29 hardened config preservation, atomic/private YAML writes, symlink/hard-link-safe managed-runtime operations, private config reads/execution and the loopback-only web dashboard. PR #32 is now merged as `749cb0f`: the core and optional-audio locks install from hash-verified wheels only, preventing source-build hooks from running in the supported install; YAML object tags are rejected by a regression test on exact PyYAML 6.0.4; the default config is explicitly tested to remain DB-less and without model Access Groups. Local suite snapshot recorded at the time: 102/102 Node and 92/92 Python. The later PR #34 release-gate CI (run `46337268885`) passed 102/102 Node and 100/100 Python tests; npm production audit found zero vulnerabilities and pip-audit found no known vulnerabilities. PR #32 passed all 14 checks: 9 Linux/Windows/macOS Node 20/22/24 combinations, provider/protocol E2E, dependency audit, Socket Project Report and Pull Request Alerts, and the full release-candidate gate including actual tarball install. The core lock resolves 112 wheel-only packages and the optional audio lock 5 wheel-only packages; npm audit found zero production vulnerabilities and the third-party notice inventory covers 116 Python core pins, 2 audio additions and 7 npm packages. The Socket scan export is now available and tracked in `docs/project/SOCKET-FINDING-DISPOSITION.md`: 2,797 raw records, 125 package identities, 956 unique alert IDs, including 47 potential-vulnerability IDs and 332 AI/security IDs. These are not confirmed vulnerability counts; all 956 currently carry organization-policy `ignore`, which is suppression, not remediation. The 47 potential-vulnerability IDs reduce to three source patterns (NumPy F2PY, vendored Meson pickle helper, PyYAML unsafe constructor); supported source-build paths are closed by wheel-only installs and the YAML load paths use SafeLoader. The remaining AI findings have documented source/call-path dispositions, including a conditional LiteLLM model-access-group fail-open that is not active in Shadow's default DB-less/master-key configuration. The old dashboard aggregate (8/35/10) differs from the raw export (47/332); reconcile the grouping/window semantics before closing the stable release gate.
- **0.9.0 web candidate:** PR #16 delivered the optional read-only `web-shadow` MVP; PR #22 added the real installed-tarball smoke; PR #29 completed explicit tests for loopback binding against host-related environment variables and shutdown/port-release semantics across POSIX and Windows. PR #29 merged as `962ba0b`; issue #11 is closed. The UI exposes only local Gateway/Ollama health and filtered aliases, rejects hostile Host/Origin and write methods, uses local static assets and security headers, and does not include HUB, Skills or MCP catalogues. The 1.0.0 dashboard remains status-only; write/admin controls require a separate authenticated CSRF-safe design review.
- **Latest main CI:** commit `749cb0f` adds wheel-only/hash-verified installation for core and optional audio dependencies, SafeLoader regression coverage and a DB-less/no-model-access-groups config invariant. PR #32 passed all 14 checks: the 9 Linux/Windows/macOS Node 20/22/24 combinations, full release candidate gates, provider/protocol compatibility, dependency audits and both Socket checks. The actual npm tarball installed and passed its smoke gate.
- **1.0.0 release pipeline:** PR #23 merged reusable `.github/workflows/release-gates.yml`, triggered on PR/main and called again by the tag-only `.github/workflows/publish.yml`. It verifies tag/package-version identity, repeats npm/Python security audits, notice coverage, all test suites, the 12-provider + OpenAI/Anthropic streaming matrix, config validation and actual tarball/CLI/doctor/web install checks before staging the exact tarball; public npm publication and dist-tag mutation are not automated and require the user's explicit approval at that moment.

## Immediate next release — `shadow-gateway@0.3.0`

`0.3.0` is the next version to build, validate and release from the published `0.2.0` baseline. The `1.0.0` target remains the later stable milestone for Dec 15; it is not a substitute for shipping the intervening releases in order.

**0.3.0 objective:** make the Gateway's provider and client compatibility concrete and evidence-backed before moving into the 0.4.x reliability/security line. Keep the product boundary Gateway-only and terminal-first.

**Evidence already available:** all 14 catalog routes across 12 LiteLLM adapter types complete text and function-tool calls against the exact LiteLLM 1.111.0 lock; four OpenAI Chat Completions / Anthropic Messages cross-protocol mock combinations pass; native OpenAI and Anthropic streamed tool-call deltas pass with partial-JSON reassembly; Linux local-Qwen E2E covers OpenCode 2.3.2, Claude Code 2.1.330, Cline 3.0.76, Kilo 7.8.40 and Continue CLI 1.5.47 tool loops, plus Aider 0.86.2 file-edit E2E.

**Before tagging `v0.3.0`:**

- **Five-client CLI E2E: passed** on Ubuntu 24.04, Windows Server 2022 and macOS in workflow run `46337268895`, covering the five pinned client versions. The local protocol mock verifies endpoint/model/auth/streaming contracts; keep it separate from live local-Qwen model/tool-loop evidence. Do not extend this result to live-provider or model-quality parity.
- Re-run the provider catalog, all 14 text/tool route checks across 12 LiteLLM adapter types, OpenAI/Anthropic bridge and streaming tests on the exact locked runtime. Keep mock-upstream evidence distinct from live-provider evidence.
- Run the full Node/Python suites, dependency audits, third-party notice validation, cross-platform CI, `npm pack`/clean-prefix tarball smoke, and read-only Doctor checks.
- Confirm the release version/tag and package metadata are exactly `0.3.0`; do not change `latest`, publish to npm, or create the public tag without the required explicit release-time approval.

The current next-release checkpoint is Nov 29–Dec 2, 2026. If a compatibility item or mandatory gate remains open, report it and move the checkpoint rather than claiming unsupported combinations.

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
| Nov 29–Dec 2 | **`0.3.0` next release**: provider/client compatibility | Integrate the validated provider/client matrix after CI and required repository checks pass; close the highest-value OpenAI/Anthropic and local-model tool-loop gaps. |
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
| **`0.3.0` (next)** | Broaden provider/client combinations and close the highest-value cross-platform client E2E gaps. | Nov 29–Dec 2 checkpoint; real local Qwen E2E includes OpenCode 2.3.2, Claude Code 2.1.330, Cline 3.0.76, Kilo 7.8.40 (tool loops), and Aider 0.86.2 (file edit). Continue provider coverage; the deterministic five-client mock E2E now passes 5/5 on Ubuntu 24.04, Windows Server 2022 and macOS (run `46337268895`); Continue CLI 1.5.47 now has deterministic and real local-Qwen tool-loop evidence against the exact LiteLLM 1.111.0 runtime, with `think: false` for the Qwen route. The exact 0.2.0 LiteLLM 1.111.0 runtime statically resolves all configured aliases across 12 LiteLLM adapter types, including 14 optional provider routes and passes four deterministic OpenAI/Anthropic cross-protocol mock-upstream combinations; live upstream checks remain separate. |
| `0.4.x` | Consolidate reliability, recovery, rollback, diagnostics, security and supply-chain hardening against the release checklist. | Dec 3–5 checkpoint. |
| `0.5.x` | Stabilize the terminal-first experience, installation/update paths, documentation, package contents and full regression coverage. | Dec 6–8 checkpoint; pre-1.0 release-readiness line. |
| `0.9.0` | Web interface release candidate. | Dec 9–12; optional local-only `web-shadow` candidate. |
| `1.0.0` | First stable release that delivers the optional local `web-shadow` interface while preserving full terminal functionality. | Target: Dec 15, 2026 at 18:00 BRT, subject to every release gate above. |

The 0.2.0 evidence gate is closed. GitHub Actions passed 9/9 jobs across Ubuntu, Windows and macOS on Node 20.12/22/24; the versioned npm tarball passed clean-prefix installation and read-only Doctor checks; and real Qwen 3.5 4B tool loops passed on Linux for OpenCode 2.3.2, Claude Code 2.1.330, Cline 3.0.76 and Kilo 7.8.40. The 0.2.0 baseline did not include Windows/macOS client-level E2E; 0.3.0 now closes that deterministic mock-contract gap, without claiming live provider/model parity. The stable web launch remains targeted at 1.0.0. Project execution and release preparation are delegated. Public npm publication and dist-tag changes still require the user's explicit approval at that moment.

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
