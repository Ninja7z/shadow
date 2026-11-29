# Shadow roadmap

The release goal is a dependable, terminal-first gateway before adding a web interface. The web experience remains the final planned delivery in the 1.0.0 milestone, not a reason to rush reliability work. The current published release and starting point for the path to the first stable version is `shadow-gateway@0.2.0` (published 2026-11-28); `0.1.9` is historical and is not the current baseline. The user-set target for `shadow-gateway@1.0.0` is **2026-12-15 at 18:00 BRT (UTC-03:00)**. This is an aggressive delivery deadline; the release gate below remains mandatory and must not be waived to hit the clock.

## Current execution snapshot — 2026-11-29

- **Published baseline:** `shadow-gateway@0.2.0`. All progress and release planning start here; `0.1.9` is historical only.
- **0.3.x compatibility:** Continue CLI 1.5.47 now has exact-LiteLLM-1.111.0 real local-Qwen text and tool-loop evidence with the Qwen-specific `think: false` setting. Existing Linux evidence also covers OpenCode, Claude Code, Cline and Kilo tool loops, plus Aider file-edit E2E. PR #17 merged the offline provider-catalog validator: all 12 catalog routes resolve against exact LiteLLM 1.111.0, OpenAI/Anthropic priority and safe endpoint/fallback policies are checked, and six policy tests pass in dedicated CI. A loopback-only mock matrix completes text requests and normalizes function tool calls through all 12 catalog adapters (12/12 each) against the exact hash-locked LiteLLM 1.111.0 runtime; a disposable LiteLLM Proxy E2E verifies all four OpenAI Chat Completions / Anthropic Messages cross-protocol text combinations (4/4), plus native OpenAI and Anthropic streamed tool-call deltas with partial JSON reassembly (2/2). Cross-platform client parity and real upstream credential/model availability remain separate work.
- **0.4.x security:** PR #24 preserves user config during rebuilds and makes YAML writes atomic/private. PR #26 hardens symlink paths across runtime copy, reset/cache cleanup, uv bootstrap, backup, rollback, recovery, manifest/state and install locks. PR #27 hardens Python/Node reads and execution for .env, local YAML, Python/LiteLLM executables, Status and Doctor against symlink/hard-link paths. PR #28 preserves the lexical Python install root so a symlinked installation root is refused before private reads. PR #29 adds host-environment isolation and process-shutdown/port-release regression coverage; it merged as `962ba0b` and closes web-shadow issue #11. Latest local suites passed 102/102 Node and 88/88 Python; PR #29 passed all 9 Linux/Windows/macOS Node 20/22/24 combinations, dependency audit, provider matrix and full release gate. npm audit found zero production vulnerabilities; CI pip-audit passed against the hash-locked Python dependencies. The notice inventory covers 116 core Python pins, 2 optional audio additions and 7 npm packages. The Socket scan still has 8 potential-vulnerability signals and 35 AI-anomaly signals across 10 packages; these are not confirmed vulnerability counts and remain untriaged pending the detailed export. No package-level export was found in the repository or conversation/library files. PR #29's automatic Socket Project Report and Pull Request Alerts checks both passed, but their checks do not replace the required authenticated report export and individual disposition. See docs/project/SOCKET-FINDING-DISPOSITION.md.
- **0.9.0 web candidate:** PR #16 delivered the optional read-only `web-shadow` MVP; PR #22 added the real installed-tarball smoke; PR #29 completed explicit tests for loopback binding against host-related environment variables and shutdown/port-release semantics across POSIX and Windows. PR #29 merged as `962ba0b`; issue #11 is closed. The UI exposes only local Gateway/Ollama health and filtered aliases, rejects hostile Host/Origin and write methods, uses local static assets and security headers, and does not include HUB, Skills or MCP catalogues. The 1.0.0 dashboard remains status-only; write/admin controls require a separate authenticated CSRF-safe design review.
- **Latest main CI:** commit `962ba0b` includes provider text/tool/streaming bridges, notice inventory coverage, packaged web-shadow smoke, the reusable full release-tag gate, managed-runtime symlink hardening, private-config read/exec protections and web bind/shutdown acceptance tests. PR #29 passed all 9 Linux/Windows/macOS Node 20/22/24 combinations, dependency security, provider compatibility and the full release candidate gate.
- **1.0.0 release pipeline:** PR #23 merged reusable `.github/workflows/release-gates.yml`, triggered on PR/main and called again by the tag-only `.github/workflows/publish.yml`. It verifies tag/package-version identity, repeats npm/Python security audits, notice coverage, all test suites, the 12-provider + OpenAI/Anthropic streaming matrix, config validation and actual tarball/CLI/doctor/web install checks before staging the exact tarball; public npm publication and dist-tag mutation are not automated and require the user's explicit approval at that moment.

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
| Nov 29–Dec 2 | `0.3.x` provider/client compatibility | Integrate the validated provider/client matrix after CI and required repository checks pass; close the highest-value OpenAI/Anthropic and local-model tool-loop gaps. |
| Dec 3–5 | 0.4.x reliability and security | Structured diagnostics, dependency/CVE triage, redaction, recovery and supply-chain review. PRs #24 and #26–#28 already close demonstrated config-loss, managed-runtime traversal and private-file read/execute gaps; the Socket package-level disposition remains an external evidence blocker. |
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
| `0.3.x` | Broaden provider/client combinations and close the highest-value cross-platform client E2E gaps. | Nov 29–Dec 2 checkpoint; real local Qwen E2E includes OpenCode 2.3.2, Claude Code 2.1.330, Cline 3.0.76, Kilo 7.8.40 (tool loops), and Aider 0.86.2 (file edit). Continue provider coverage and cross-platform gaps; Continue CLI 1.5.47 now has deterministic and real local-Qwen tool-loop evidence against the exact LiteLLM 1.111.0 runtime, with `think: false` for the Qwen route. The exact 0.2.0 LiteLLM 1.111.0 runtime statically resolves all 48 configured aliases across 12 adapters and passes four deterministic OpenAI/Anthropic cross-protocol mock-upstream combinations; live upstream checks remain separate. |
| `0.4.x` | Consolidate reliability, recovery, rollback, diagnostics, security and supply-chain hardening against the release checklist. | Dec 3–5 checkpoint. |
| `0.5.x` | Stabilize the terminal-first experience, installation/update paths, documentation, package contents and full regression coverage. | Dec 6–8 checkpoint; pre-1.0 release-readiness line. |
| `0.9.0` | Web interface release candidate. | Dec 9–12; optional local-only `web-shadow` candidate. |
| `1.0.0` | First stable release that delivers the optional local `web-shadow` interface while preserving full terminal functionality. | Target: Dec 15, 2026 at 18:00 BRT, subject to every release gate above. |

The 0.2.0 evidence gate is closed. GitHub Actions passed 9/9 jobs across Ubuntu, Windows and macOS on Node 20.12/22/24; the versioned npm tarball passed clean-prefix installation and read-only Doctor checks; and real Qwen 3.5 4B tool loops passed on Linux for OpenCode 2.3.2, Claude Code 2.1.330, Cline 3.0.76 and Kilo 7.8.40. Client-level E2E was not run on Windows/macOS and these results do not imply parity for every provider/model combination; that expansion belongs to 0.3.x. The stable web launch remains targeted at 1.0.0. Project execution and release preparation are delegated. Public npm publication and dist-tag changes still require the user's explicit approval at that moment.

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
