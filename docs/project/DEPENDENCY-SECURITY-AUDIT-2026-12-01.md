# Dependency security follow-up — 2026-12-01

## New finding from the main-branch audit

The dependency-audit workflow for commit `f0cf8fd` (run [46737829064](https://github.com/Ninja7z/shadow/actions/runs/46737829064)) reported one known Python advisory after the npm production audit completed with zero vulnerabilities:

| Package | Pinned version | Advisory | Affected range | Fixed version | Evidence |
|---|---:|---|---|---:|---|
| `semver` | 3.1.2 | CVE-2026-140095 / GHSA-3qgw-g8j9-rcg4 | `<3.1.3` | 3.1.3 | [GitHub advisory](https://github.com/python-semver/python-semver/security/advisories/GHSA-3qgw-g8j9-rcg4), [fix release](https://github.com/python-semver/python-semver/releases/tag/3.1.3) |

The issue is super-quadratic regular-expression backtracking in `_LAST_NUMBER` when `Version.parse` / `bump_build` process an attacker-controlled build identifier. A sufficiently long crafted value can monopolize the Python process. The upstream project fixed this in `3.1.3`; see also the [CVE record](https://www.cve.org/CVERecord?id=CVE-2026-140095).

## Remediation applied locally

- `requirements.constraints.txt`: raised the exact constraint from `semver==3.1.2` to `semver==3.1.3`.
- `requirements.txt`: raised the lower bound to `semver<4,>=3.1.3`, so an unconstrained requirements install cannot select the vulnerable release.
- `requirements.lock`: regenerated with `uv pip compile`, retaining the universal Python 3.12 lock and SHA-256 hashes; only the `semver` package record changed.
- `THIRD_PARTY_NOTICES.md`: updated the exact package version and PyPI reference. The declared license evidence remains BSD-3-Clause; inventory validation passes.
- `tests/test_third_party_notices.py`: added a regression assertion that the lock, constraints, requirements input and notice inventory all retain the fixed version.
- `docs/project/socket-semver-remediation-2026-12-01.csv`: preserves the one historical Socket URL-string row still tied to `semver==3.1.2`, maps it to current locked `3.1.3`, and explicitly states that this Socket URL signal is not the CVE finding.

No advisory suppression or scanner exception was added. The dependency is upgraded to the upstream fixed release.

## Verification status

- The failed audit run is intentionally preserved as evidence of the finding; its release-gates dependent job failed at the same audit step before later release checks could execute.
- Local third-party notice validation passed after the version update.
- Local `pip-audit` was attempted, but the LiveUSB host did not receive a response from the external advisory service within the session; that local attempt was terminated. Do not treat it as a pass.
- The updated lock must pass the fresh GitHub dependency-audit and release-gates workflows before this remediation is considered verified. No npm package version, tag or dist-tag is changed by this dependency fix.

## Post-remediation verification — 2026-12-01

The fixed `semver==3.1.3` lock has now passed the fresh GitHub security and release gates on current `main` commit `300ad915d72e8ef319612231299f34bcf38731c4`:

- Dependency security audit run [#95](https://github.com/Ninja7z/shadow/actions/runs/46742435345): **success**. The npm production audit, Python core + optional-audio audit, and third-party notice/lock checks all completed successfully.
- Release candidate gates run [#74](https://github.com/Ninja7z/shadow/actions/runs/46742435517): **success**. This includes fresh npm/Python audits, hash-locked runtime creation, Python and Node regression suites, provider/protocol checks, npm tarball build, and installation/verification of that tarball.
- The local `npm audit --omit=dev --audit-level=low --offline` also reports zero vulnerabilities; this offline result is supplemental and is not substituted for the successful CI audit.

The earlier failed audit run remains historical evidence of the original `semver==3.1.2` advisory. The current locked dependency is `3.1.3`; no advisory suppression was added. This verifies the dependency-audit gate for the current commit, but it does **not** close any of the separate 911 Socket alert keys in the raw Socket register.

## Bootstrap fallback hardening — 2026-12-02

The no-`uv` runtime provisioning fallback no longer runs `pip install --upgrade pip` against the live package index. It now invokes `python -m ensurepip --upgrade`, using the pip wheel bundled with the same Python installation, then installs `requirements.lock` with `--require-hashes --only-binary=:all:`. This removes the only unpinned network package installation found in the supported runtime setup path while preserving a fallback for systems without the managed `uv` binary. The regression test asserts the exact `ensurepip` command and the subsequent hash/wheel constraints. CI-only installation of test tools (PyYAML and `uv`) remains separate from the shipped runtime installer.

## CI bootstrap tooling pins — 2026-12-02

The six GitHub Actions workflows that install Python tooling now pin uv==0.13.9, matching UV_VERSION and the installer-script SHA-256 pins in src/installer.js. The three platform workflows also install PyYAML==6.0.4, matching requirements.lock. Both tools are installed with --only-binary=:all: --no-deps, preventing source builds and incidental dependency resolution during CI bootstrap. The staged npm publisher uses npm CLI 12.2.3 instead of npm@latest and skips package install scripts while bootstrapping the publisher. tests/test_ci_tool_pins.py and tests/test_release_workflow.py guard these alignments so future toolchain updates are deliberate.

## Immutable GitHub Actions and automated update review — 2026-12-02

All third-party `uses:` references in the eight workflows are now aligned on the reviewed Actions v6 runtime and pinned to the 40-character commit SHA resolved from the official action tag (the `v6` tag remains in a YAML comment for review). This removes the remaining v4/v5 runtime drift without moving to the newer v7 major during this stabilization pass. `.github/dependabot.yml` now checks `github-actions` and npm dependencies weekly and opens reviewable pull requests (maximum five per ecosystem); no auto-merge or automatic deployment is configured. `tests/test_ci_tool_pins.py` rejects mutable action tags and verifies the Dependabot update scope.


## Dependency auditor toolchain pin — 2026-12-02

The Python audit command previously resolved the `pip-audit` executable without an exact version. Both `.github/workflows/dependency-audit.yml` and `.github/workflows/release-gates.yml` now invoke `pip-audit==2.10.1` through the already pinned `uv==0.13.9` bootstrap. This is the current published PyPI release reviewed for this stabilization pass. `tests/test_ci_tool_pins.py` now rejects an unpinned auditor invocation. This pins the audit tool itself; it does not replace the successful advisory scan or imply that dependency findings are closed.
