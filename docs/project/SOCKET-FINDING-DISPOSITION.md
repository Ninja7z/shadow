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

The 47 potential-vulnerability alert IDs collapse to four package/file/description signatures, representing three distinct behavior classes because one NumPy finding appears under two equivalent extracted source paths:

| Package / version | Source location | Socket description / triage |
|---|---|---|
| `numpy==2.5.5` (optional audio lock) | `numpy/f2py/capi_maps.py` (two extracted path variants) | `.f2py_f2cmap` content is passed to `eval`. Build-time arbitrary code execution is possible if an attacker can modify the mapping file. Review whether Shadow's audio installation/build path ever consumes attacker-controlled mapping files; do not treat the package's mere presence as proof of runtime reachability. |
| `numpy==2.5.5` (optional audio lock) | `vendored-meson/meson/mesonbuild/scripts/regen_checker.py` | Meson build helper unpickles `regeninfo.dump` / `coredata.dat`, then uses deserialized data in subprocess command construction. Risk is conditional on attacker control of build artifacts or inputs; inspect whether this helper is invoked by Shadow's build/install workflow. |
| `pyyaml==6.0.4` (base lock, via `mcp`) | `yaml/constructor.py` | `FullConstructor` / `UnsafeConstructor` support Python-specific YAML tags and object construction. This is a capability of PyYAML, not proof that Shadow invokes unsafe loading. Shadow's `scripts/shadow.py::load_yaml` uses `yaml.safe_load`, which rejects these tags. A local uncommitted regression test currently exercises rejection of `!!python/object/apply`; retain and run it before disposition. |

The two NumPy source paths are in `requirements-audio.lock`; PyYAML is pinned in `requirements.lock`. These are exact lock matches. The application-level `safe_load` evidence reduces the PyYAML exposure for Shadow's own configuration loader, but does not establish that every transitive consumer avoids unsafe loaders. NumPy's build-helper findings also need call-path/reachability review before accepting or dismissing them.

The AI-related export contains 332 distinct Socket alert IDs (`gptAnomaly` + `gptSecurity`) across 30 package identities (8 packages overlap between the two types). After grouping repeated alert IDs by package, source location and description, this becomes 114 code-location/description signatures (92 anomaly + 22 security). These are scanner assessments, not 332 confirmed vulnerabilities or malware incidents. Most need source/call-path verification; the alert description and confidence are leads, not proof.

**Reconciliation:** the earlier dashboard aggregate (8 potential-vulnerability signals / 35 AI-anomaly signals / 10 Python packages) does not match the raw scan export's 47 / 332 alert IDs. Do not overwrite either count or assume the dashboard report and raw export use identical grouping/window semantics. The raw export is the stronger finding-level evidence for this scan; reconcile the count difference with Socket's report semantics before closing the 1.0.0 gate.

**Current disposition remains Open.** No finding is marked false positive or resolved solely from these counts. Next steps: trace the three behavior classes and the 114 AI signatures against exact locked source and Shadow call paths; review the new `safe_load` regression test; record individual dispositions and rerun the scan after any remediation. The raw JSON and API token remain outside Git.

