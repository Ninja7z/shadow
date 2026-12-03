# Shadow Gateway 0.4.0 release audit — 2026-12-02

## Scope and baseline

- Repository: `Ninja7z/shadow`; branch `main`; audited baseline `e0e40f3fff39e1978148e092fe957a8076347b32`.
- Working tree was clean at audit start and matched `origin/main`. No branch, Gateway restart or runtime rebuild was used.
- Stable candidate version is `0.4.0` in `package.json` and `package-lock.json`; annotated tag `v0.4.0` points to `881d6371428ce64378caec30dc0e26212b2f25e3`. Tag workflow run `46999811344` passed every release gate and completed npm staging. Public npm publication remains pending explicit owner approval.

## Phase 1 — audit evidence

- All seven GitHub Actions workflows for `e0e40f3` completed successfully: Linux, macOS, Windows, client compatibility E2E, provider/protocol E2E, dependency security audit and release candidate gates.
- The latest full local verification recorded for this tree is 245 Python tests and 105 Node tests passing. The release-gate workflow also verifies hash-locked, wheel-only runtime installation, third-party notice inventory, provider routes, protocol bridges and the installed npm tarball.
- The supported request path has a Shadow ASGI boundary before LiteLLM parsing/authentication: multipart and compressed bodies are rejected; JSON bodies are capped at 32 MiB and 8,192 chunks; concurrent request buffering is bounded; unsupported file, batch, skill, guardrail, MCP, OAuth, agent/A2A, vector-store, policy, tool and Realtime routes are blocked. The review is specific to the supported Shadow start path and does not claim the entire upstream LiteLLM package is vulnerability-free.
- npm production audit and Python core/optional-audio advisory audit passed in GitHub Actions. The known `semver==3.1.2` advisory is fixed at `3.1.3`; no suppression was added.

## Phase 2 — findings and release analysis

Current Socket export (`2026-11-30`, reconciled `2026-12-01`): 2,770 package records, 116 package identities, 8,127 alert occurrences and 911 unique alert keys. Severity fields contain 633 low and 278 middle; no high/critical severity values appear in this export. The nested `gptAnomaly` risk field reports `medium` while the corresponding raw severity field says `low`; both values remain preserved. All 911 raw rows remain `OPEN` and carry organization-policy `ignore`; neither value means remediation.

| Group | Keys | Evidence state |
|---|---:|---|
| Potential vulnerabilities | 47 | Per-key source-signature/call-path crosswalk; upstream capabilities remain open, with supported-path mitigations documented |
| AI security/anomaly | 322 | Per-key source/reachability crosswalks; one upstream Hugging Face CLI path-traversal residual remains outside the Gateway request path |
| License categories | 57 | Exact package/version joins; all 23 flagged distributions have license-file paths in raw Socket metadata; npm artifact does not bundle Python dependency binaries; legal interpretation is not claimed |
| Other behavior/capability | 485 | Dependency scope and partial source crosswalks; not all findings have source-level reachability dispositions |

The retained raw JSON was found in `/home/mint/.cache/shadow-socket-scan-9ee03f2d.json` (outside Git). It confirms the CSV: 303 execution-related keys across `shellAccess`, `usesEval`, `envVars`, `filesystemAccess`, `networkAccess`, `installScripts` and `hasNativeCode`; 100 have source locations and 203 do not. A consolidated per-key gap ledger now records all 203 at `docs/project/socket-pathless-execution-evidence-2026-12-02.csv`. For `shellAccess`, 389 raw occurrences span 51 keys; 4 occurrences have file paths and 385 do not, leaving 47 keys without source locations. The 177 `urlStrings` keys account for 1,325 raw occurrences and zero file paths; URL strings are not evidence of observed network requests. The five `gptDidYouMean` keys have package ancestry/provenance notes but remain open.

The exact `huggingface_hub==2.4.0` cached source shows a potential local path escape if a marketplace `BucketFile.path` contains `..`: `huggingface_hub/cli/_skills.py:245-248` joins the path under the install directory without rejecting traversal, while `huggingface_hub/hf_api.py:15159-15171` accepts the supplied absolute destination for writing without a containment check. This requires a malicious/compromised bucket path and manual use of `hf skills add/update`; Shadow does not invoke the helper from its Gateway request path. It remains an upstream CLI residual, not a confirmed remote Gateway exploit, and is not marked fixed or false positive.

## Phase 3 — correction and disposition

- Pinned `pip-audit==2.10.1` in both dependency-audit and release-gates workflows; added a regression test so the auditor cannot silently float.
- Updated `CHANGELOG.md` and the dependency audit record.
- Post-change local verification passed: 249 Python tests, 105 Node tests and `git diff --check`. The Node WebAuthn/deprecation tests use injected npm/browser/token mocks; no npm registry mutation was executed by the test suite.
- Added a 203-row source-evidence gap ledger; preserved all 911 Socket rows as `OPEN`; no finding was discarded without source evidence.
- Enriched all 57 license rows with exact raw-scan license-file evidence across 23 distributions. The npm release does not bundle Python dependency artifacts; a release-gate check now rejects wheels, native libraries, `node_modules` and virtual environments. This is not legal advice or license clearance.
- Prepared the stable `0.4.0` version, aligned npm lock/changelog, pushed tag `v0.4.0`, passed the exact tag release gates and completed npm staging. Public npm publication remains a separate owner-approved step.

## 0.4.0 release decision

**Release gates passed; the exact `v0.4.0` artifact is staged and awaits public npm approval.** The 911-key finding-level closure requirement appears under the `1.0.0 exit criteria` section of the 1.0.0 plan; it is not listed as a separate interim 0.4.x checkpoint. The shared release safety gate still applies: no unresolved critical/high issue, and lower-severity findings must have a written disposition. The current Socket export has only low/middle raw severity values. All 911 raw rows remain `OPEN`; the 203 source-location gaps are individually recorded as unresolved evidence gaps, not cleared or discarded. The 57 license rows have exact license-file paths and a documented npm distribution-scope assessment; no legal opinion is claimed. The conditional upstream Hugging Face CLI path-escape residual is documented and is not on the Gateway request path. The exact tag workflow passed every release gate and the npm staging job succeeded. A read-only registry check still returns 404 for `shadow-gateway@0.4.0`; `latest` remains `0.3.0` and `beta` remains `0.4.0-beta.1`. Keep every residual visible; public npm publication still requires the owner's explicit approval at publication time. The complete 911-key evidence closure remains a 1.0.0 milestone.
