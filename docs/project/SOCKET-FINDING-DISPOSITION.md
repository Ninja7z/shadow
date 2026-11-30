# Socket scan finding disposition

**Snapshot:** 2026-11-29
**State:** Open, waiting for the package-level finding export
**Latest availability check:** 2026-11-29; no package-level JSON/CSV export was present in the repository or conversation/library files. PR #29's automatic Socket Project Report and Pull Request Alerts checks both passed, but the generated report link was not accessible outside the authenticated Socket session. These status checks do not provide or replace the finding-level export.
**Release relevance:** Required before the 1.0.0 stable tag

## What the aggregate currently says

The project security handoff records an aggregate Socket scan result of:

- 8 potential-vulnerability signals
- 35 AI-anomaly signals
- 10 Python packages represented

These are scanner findings/signals, **not 43 confirmed vulnerabilities**. They are also not cleared or false positives. The aggregate lacks enough package/file-level evidence to make either conclusion safely.

## Evidence required for each finding

Import the raw Socket JSON/CSV export and preserve the original finding identifier. Create one row for every distinct finding, even when multiple findings point to the same package.

| Field | Required evidence |
|---|---|
| Finding ID | Stable Socket rule/advisory ID and original finding identifier |
| Package | Normalized distribution name, exact version, source (direct/transitive), dependency chain |
| Location | Wheel/source file path, line/range or exported code snippet |
| Classification | Potential vulnerability, AI anomaly, malware/supply-chain risk, or other exact Socket category |
| Severity / confidence | Socket severity, confidence, detection rule and scanner/database version |
| Behavior | What the code actually does, including imports, call sites and runtime trigger conditions |
| Reachability | Whether Shadow imports/calls the behavior, under which feature or user action, and whether it is reachable in the shipped install |
| SDK justification | Exact upstream documentation/source showing expected behavior, where applicable |
| Disposition | Confirmed issue, expected SDK behavior, false positive with evidence, accepted risk, mitigated, or unresolved |
| Action | Upgrade, patch, remove, constrain, isolate, document, or no action with rationale |
| Verification | Regression test, independent reproduction, upstream issue/commit, or other verifiable evidence |
| Owner / date | Reviewer and disposition date |

## Triage rules

1. Do not convert the aggregate counts into a vulnerability count or mark findings false positive without their individual evidence.
2. Trace every flagged package to the exact pinned version and dependency path in `requirements.lock` or `requirements-audio.lock`.
3. Compare flagged behavior with the package's exported file/snippet and upstream source for that exact version. An SDK needing subprocess, filesystem, network or environment access is not by itself proof of malicious behavior; the actual call site and data flow must be reviewed.
4. Confirm whether flagged code is imported or invoked by Shadow's normal install/start path, only by an optional feature, or not reachable from the shipped code.
5. For a confirmed vulnerability, record the affected range, fix version/commit and a regression check. For an accepted risk, record why the behavior is necessary, its trigger/permissions and compensating controls.
6. Re-run the scanner after dependency or code changes and retain the before/after exports.

## 1.0.0 exit criteria

- 100% of the 8 potential-vulnerability signals and 35 AI-anomaly signals have an individual package/version/location and a documented disposition. If the export reveals a different finding count, reconcile the discrepancy and triage every exported finding.
- No unresolved critical/high vulnerability, malware or confirmed malicious behavior remains.
- Any expected SDK behavior or false positive has a source-level explanation tied to the exact locked version and reachable code path.
- Every remediation has a regression test or a recorded reason why a test is not applicable.
- The final scan/export and disposition table are retained with the release evidence.

The dependency advisory audits and `THIRD_PARTY_NOTICES.md` validator are complementary controls. They do not replace this Socket finding-level review.


## Dashboard corroboration and export route (2026-11-29, 22:55–22:57 BRT)

The authenticated Socket dashboard was revisited with the repository selector set to `shadow` and the latest PR #30 scan ID `3a1157d0-8cb3-44c9-8c5b-4bc07b62fe3b`.

| Dashboard view | Observed result | What it does / does not establish |
|---|---|---|
| Top 25 CWE report | 0 occurrences in all 25 CWE categories; Socket Alert Database timestamp 22:55 on 2026-11-29; report description uses the last 24 hours | No recent CWE alert occurrences in this aggregation window. Not a historical disposition of the 8 earlier potential-vulnerability signals. |
| OWASP Top 10 report | 0 occurrences in all 10 OWASP categories; timestamp 22:56 on 2026-11-29; report description uses the previous day | No occurrences in this aggregation window. Not proof that the old findings are resolved. |
| Reachability report | “No reachability data available”; timestamp 22:55 | No reachability conclusion can be drawn. In particular, this must not be interpreted as “unreachable” or “not vulnerable”. |
| Dependency inventory | 125 packages (119 direct, 6 transitive) in the dashboard snapshot | Package health scores are separate dimensions. For example `pygments@2.21.0` had overall 70 but vulnerability 100; `anyio@4.16.0` had overall 90 and vulnerability 100. Overall score is not a vulnerability count. |

The Alerts route and SBOM/report routes for both the previous snapshot and the latest PR #30 scan returned Socket “Server Error” pages during this session. The aggregate reports and dependency inventory remained accessible. No alert row, stable finding ID, source path, line or code snippet could be recovered from the failing views.

### Supported read-only retrieval path

Socket's current documentation describes these read paths:

- `socket scan view <SCAN_ID> --json` retrieves raw scan data; requires the `full-scans:list` token scope.
- `socket scan report <SCAN_ID> --json --fold=none` returns security-policy alerts nested by ecosystem, package, version, file and line; requires `full-scans:list` and `security-policy:read`, and consumes 2 quota units.
- The official `POST /v0/orgs/{org_slug}/full-scans/{full_scan_id}/format/csv` endpoint exports all alerts with package details; it consumes 1 quota unit and requires authenticated API access. The CLI `view` route is preferable first because it is read-only and can preserve the raw finding payload.

At this check, `socket` CLI was not installed, `SOCKET_CLI_API_TOKEN` was absent, and no Socket CLI config file existed in the usual user locations. No API token was created, no credentials were read or printed, and no API access-control mechanism was bypassed. The dashboard's Free-plan access remained unchanged.

**Current disposition remains Open.** The zero-count daily aggregations are useful current evidence, but they do not replace the required finding-level export. To close this gate, provide a read-only Socket API token with the documented `full-scans:list` scope (and `security-policy:read` for `scan report`), or provide the raw JSON/CSV export for scan `3a1157d0-8cb3-44c9-8c5b-4bc07b62fe3b`. Then reconcile all findings, including AI-anomaly signals, one by one. Do not approve the 1.0.0 stable tag based on dashboard aggregates alone.


A final check of Socket Settings → Integrations → API Tokens displayed **“No API tokens”** and **“No OAuth applications connected”** for the organization. This confirms there is no existing organization token available to reuse; a new restricted token must be created by an organization administrator before the CLI/API path can be used.

## Raw scan export recovered (2026-11-29, 20:50 BRT)

The organization API token was supplied locally in `~/Desktop/TOKEN.api`. Its contents were not printed, copied into chat, committed, or added to persistent CLI configuration. The Socket CLI authenticated successfully and retrieved scan `3a1157d0-8cb3-44c9-8c5b-4bc07b62fe3b` using the read-only `socket scan view <SCAN_ID> --json` route. The CLI's organization selection was `cristnzx`; the choice was not persisted as the default organization.

Raw response is retained outside the repository at `~/.cache/shadow-socket-scan-3a1157d0.json` (not a release artifact and not committed). The API response contains repeated package rows, so counts below distinguish raw records, unique package identities and distinct Socket alert IDs:

| Measure | Export result |
|---|---:|
| Raw package records | 2,797 |
| Unique package identities (ecosystem + name + version) | 125 |
| Unique npm / PyPI packages | 7 / 118 |
| Unique Socket alert IDs | 956 |
| Unique alert IDs in `potentialVulnerability` | 47 |
| Unique alert IDs in `gptAnomaly` | 296 |
| Unique alert IDs in `gptSecurity` | 36 |
| Unique alert IDs in `license` category | 57 |
| Socket alert severities | 661 low, 295 middle; no high/critical severity values in this export |

The 47 potential-vulnerability alert IDs collapse to three package/file/description signatures. All 47 are `middle` severity in the `supplyChainRisk` category; Socket currently assigns them `action: ignore` via organization policy. That is an alert-suppression decision, not a technical fix or a false-positive disposition:

| Package / version | Source location | Socket description / triage |
|---|---|---|
| `numpy==2.5.5` (optional audio lock) | `numpy/f2py/capi_maps.py` | `.f2py_f2cmap` content is passed to `eval`; build-time arbitrary code execution is possible if an attacker can modify the mapping file. The supported optional-audio installation is now restricted to wheels only, so it cannot invoke NumPy source-build hooks. Shadow does not invoke F2PY or consume `.f2py_f2cmap`; residual risk remains if an operator bypasses the documented install path or manually runs F2PY against untrusted build inputs. |
| `numpy==2.5.5` (optional audio lock) | `vendored-meson/meson/mesonbuild/scripts/regen_checker.py` | Meson build helper unpickles `regeninfo.dump` / `coredata.dat` before constructing subprocess commands. The supported optional-audio install is now restricted to wheels only, preventing this source-build helper from running during installation. Shadow does not invoke Meson or build NumPy from source in its supported workflow; residual risk remains for manual source builds. |
| `pyyaml==6.0.4` (core lock; also used by LiteLLM) | `yaml/constructor.py` | `FullConstructor` / `UnsafeConstructor` support Python-specific YAML tags. Shadow's `load_yaml` uses `yaml.safe_load`; the user-added regression test passes against the exact locked PyYAML 6.0.4 and rejects `!!python/object/apply`. The only `yaml.load` use found in the managed LiteLLM runtime passes `_OpenAPISafeLoader`, a subclass of `yaml.SafeLoader`. A separate PyYAML sample (`examples/yaml-highlight/yaml_hl.py`) uses `full_load`, but it is an example and is not invoked by Shadow. No unsafe YAML loader was found in Shadow's code paths. |

The two NumPy source paths are in `requirements-audio.lock`; PyYAML is pinned in `requirements.lock`. These are exact lock matches. The audio installation commands in both operator guides now use `--only-binary=:all:` and the Linux/macOS/Windows CI jobs dry-run the exact audio lock with that constraint. The Linux dry run resolved all five locked audio packages from wheels only. The PyYAML application path has been tested at the exact pinned version. These mitigations close the supported install/load paths, but do not erase the upstream capabilities reported by Socket.

The AI-related export contains 332 distinct Socket alert IDs (`gptAnomaly` + `gptSecurity`) across 30 package identities (8 packages overlap between the two types). The export has 296 `gptAnomaly` and 36 `gptSecurity` IDs. These are scanner assessments, not 332 confirmed vulnerabilities or malware incidents. The dominant repeated signals include code-generation/build helpers (CFFI and NumPy), optional serialization or plugin capabilities (APScheduler, Polars, Pygments, MCP), and package example/documentation files. The higher-impact source notes still require individual call-path review; alert confidence and notes are leads, not proof. All 956 alert IDs in this export currently carry an organization-policy `ignore` action, which must not be mistaken for remediation.

**Reconciliation:** the earlier dashboard aggregate (8 potential-vulnerability signals / 35 AI-anomaly signals / 10 Python packages) does not match the raw scan export's 47 / 332 alert IDs. Do not overwrite either count or assume the dashboard report and raw export use identical grouping/window semantics. The raw export is the stronger finding-level evidence for this scan; reconcile the count difference with Socket's report semantics before closing the 1.0.0 gate.

**Current disposition remains Open.** No finding is marked false positive or resolved solely from these counts. Next steps: finish call-path triage for the remaining AI security/anomaly flags; keep the source-build and unsafe-YAML mitigations covered by CI; request a fresh Socket scan and compare finding IDs after these changes. Do not change organization-wide alert policy or assume an `ignore` action means resolved. The raw JSON and API token remain outside Git.

