# Shadow Gateway 1.0.0 release plan

**Target:** 2026-12-15, 18:00 BRT (UTC-03:00)

**Current published release:** `shadow-gateway@0.3.0` (published 2026-11-30; npm `latest=0.3.0`)

**Immediate next release line:** `shadow-gateway@0.4.x` (reliability and security hardening)

**Later stable milestone:** `shadow-gateway@1.0.0` (target 2026-12-15; 0.1.9 is historical)

**Scope:** Shadow Gateway only. `0.3.0` is published; proceed through `0.4.x`, `0.5.x` and `0.9.0` before the `1.0.0` stable milestone.

## Product boundary

Shadow Gateway remains a self-hosted, terminal-first multiprovider API gateway. It does not absorb Shadow HUB, Skills, MCP catalogues, tool marketplaces, agent orchestration, or the future Shadow AI product. The 1.0.0 web interface is an optional local control surface for the Gateway, not a new HUB.

## Execution checkpoints

- **Nov 30–Dec 2 — `0.3.0` (published):** provider/client compatibility, OpenAI first and Anthropic second, real local-model tool loops, high-value cross-platform client coverage. The deterministic headless E2E for OpenCode, Claude Code, Cline, Continue and Aider passes on Ubuntu 24.04, Windows Server 2022 and macOS (latest revalidation: Actions run `46342234807`): 5/5 clients and 7 authenticated loopback requests per OS. The tagged release workflow repeated the complete release gates and successfully staged the actual tarball; the user approved its publication in npm. The public tarball checksum was downloaded and compared against the staged artifact. Keep this mock-contract evidence distinct from live local-model and provider evidence. The provider catalog now adds Inflection Pi 3.0 and Pi 3.1 Preview as OpenAI-compatible routes on the same private `INFLECTION_API_KEY`; the Pi 3.1 tool-calling capability remains beta. The exact LiteLLM 1.111.0 catalog/matrix check passes 14/14 text routes and 14/14 tool-call serialization routes via loopback mocks. No live Inflection request or billing event is claimed; both variants are paid/manual-only and excluded from `shadow-auto`.
- **Dec 3–5 — 0.4.x (next):** reliability and security hardening, structured diagnostics, dependency/CVE triage, redaction and recovery regression tests. The first active guard blocks `DATABASE_URL`/`database_url` and `model_info.access_groups` because LiteLLM 1.111.1 retains the conditional empty-group fail-open found in 1.111.0. Shadow remains single-user/local-only until upstream is fixed and dedicated authorization E2E coverage exists.
- **Dec 6–8 — 0.5.x:** terminal UX and packaging freeze, bilingual docs, clean install/update/rollback and npm tarball verification.
- **Dec 9–12 — 0.9.0:** stabilize and visually review the delivered optional `web-shadow` local-only candidate. PR #29 completed cross-platform bind and shutdown acceptance tests; no remote exposure, HUB, Skills or MCP features.
- **Dec 13–14 — 1.0.0-rc:** full cross-platform regression, license/notice review against the actual package, clean tarball install, security and release checklist.
- **Dec 15 by 18:00 — 1.0.0:** complete the stable release candidate only after every gate passes. Public npm publication requires the user's explicit approval at that moment; pause for mandatory npm/2FA or platform confirmation.

## Mandatory release gates

1. Terminal installation, setup, provider configuration, start, status, doctor, update, rollback and recovery work without the web UI. Rebuild/setup preserves `.env`, `config/shadow.yaml`, `config/providers.local.yaml` and user data; an existing config is regenerated only through explicit `refresh`. Existing POSIX config files are restricted to 0600 without rewriting their content. Runtime sync/reset, uv bootstrap, backup, rollback, recovery, manifest/state writes and install locks must reject symlinked roots, managed parent directories and managed targets; runtime/manifest/state files use exclusive same-directory temporary files and atomic promotion. YAML writes use same-directory atomic replacement, private temporary files (0600 on POSIX), and reject symlink or out-of-tree targets. Python-side credential/YAML reads and Node-side CLI/catalog/status/Doctor reads must refuse symbolic-link roots, managed parents and final targets; private updates use exclusive same-directory temporary files and atomic replacement. The managed Python and LiteLLM executables are validated before execution.
2. The optional web UI binds to loopback by default. The 1.0.0 surface remains status-only and read-only, with no state-changing or administration endpoints; it rejects hostile Host/Origin and cross-site requests, exposes no secrets, uses strict security headers, and offers no remote bind option. Any future state-changing local action requires a separate authentication, CSRF/same-origin and input-validation design review before implementation. The packaged dashboard must pass the installed-tarball smoke test in Linux CI.
3. OpenAI-compatible APIs are the primary target; Anthropic Messages is second. Other adapters are documented as separate provider contracts. The provider catalog must resolve against the exact hash-locked LiteLLM version in CI; every catalog adapter must complete text and function-tool calls against a loopback-only mock; OpenAI Chat Completions and Anthropic Messages must pass the disposable Gateway bridge test, including streamed tool-call deltas and partial-JSON reassembly; and paid/mixed providers must remain excluded from automatic fallback unless an explicit consent design is introduced.
4. No unresolved critical/high security finding, known data-loss bug, or release-blocking regression. Lower findings have a written disposition.
5. Linux, Windows and macOS CI pass on supported Node versions; clean npm tarball installation and diagnostics pass.
6. Third-party notices match the exact shipped dependencies and artifacts. CI must verify that every version in the core Python lock, optional audio additions and npm lock has a matching versioned notice row. This inventory check does not approve license terms: review upstream license files and bundled binary notices for the exact artifacts, including LGPL source/replaceability requirements before redistributing optional audio. MIT covers Shadow-owned Gateway code only; each provider, model, SDK and service retains its own license, terms, commercial permissions, pricing and privacy rules.
7. The reusable `release-gates.yml` must pass on the release branch and is invoked again by `publish.yml` for the exact version tag; the tag must match `package.json`. Only after every audit, test, provider, packaging, diagnostic and license-inventory gate passes may the release workflow stage the exact artifact. Public npm publication and dist-tag mutation are not automated and require the user's explicit approval at that moment; mandatory npm/2FA remains an account-owner action.
8. Socket finding-level review is mandatory before the stable tag. The recovered scan `3a1157d0-8cb3-44c9-8c5b-4bc07b62fe3b` contains 2,797 raw records, 125 unique package identities and 956 unique alert IDs: 47 `potentialVulnerability`, 296 `gptAnomaly` and 36 `gptSecurity`. The 47 potential-vulnerability IDs collapse to three source patterns (NumPy F2PY `eval`, NumPy vendored-Meson pickle, PyYAML unsafe constructors); the supported NumPy source-build paths are now blocked by wheel-only installation, and Shadow/LiteLLM YAML loading is SafeLoader-based and tested at the exact pin. The 332 AI/security IDs have been reviewed against exact locked source and grouped into optional integrations, examples/build helpers and a conditional LiteLLM Model Access Group fail-open; that access-group path is not active in the generated DB-less/master-key configuration, and must remain unsupported until upstream fixes its non-matching-group behavior. All 956 Socket IDs carry an organization-policy `ignore` action; this is suppression, not remediation. The old dashboard aggregate (8 potential-vulnerability / 35 AI-anomaly / 10 packages) does not match the raw export and must not be silently substituted. Keep the tag blocked until the remaining AI findings/count discrepancy have an evidence-backed disposition in [SOCKET-FINDING-DISPOSITION.md](SOCKET-FINDING-DISPOSITION.md), and until no critical/high vulnerability, malware or confirmed malicious behavior remains. Aggregate-only false-positive declarations are not accepted.

## Daily operating rules

- Start from the published `0.3.0` baseline. References to `0.2.0` and `0.1.9` describe historical artifacts/licenses only, never the current release.
- Routine project changes, PR creation/updates/merges, CI monitoring, local validation and release preparation are delegated; do not interrupt for routine approvals.

- Prefer small, reviewable PRs with deterministic tests and a clear rollback path.
- Never claim a mock upstream test is a live provider test.
- Never claim a client/model/OS combination is supported without recorded evidence.
- Do not add features outside the Gateway boundary to meet the deadline.
- If a release gate is not met, surface the blocker immediately; the date is a target, not permission to ship known unsafe behavior.
