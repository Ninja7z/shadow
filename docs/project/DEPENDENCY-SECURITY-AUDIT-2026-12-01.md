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
