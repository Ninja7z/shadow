# Socket scan finding disposition

**Snapshot:** raw scan created 2026-11-29; reconciliation continued 2026-11-30
**State:** raw export recovered and normalized into a 956-row alert register; all 956 rows remain OPEN pending finding-level disposition
**Current scan under review:** `3a1157d0-8cb3-44c9-8c5b-4bc07b62fe3b` (repository `shadow`, branch `main`, commit `508fbca6399ec04ab063d8fec819eaf264e62906`)
**Register:** [`socket-alert-register-2026-11-29.csv`](socket-alert-register-2026-11-29.csv), one row per stable Socket alert key; the raw JSON and API token remain outside Git
**Release relevance:** mandatory gate before the 1.0.0 stable tag; this register does not mean all findings are resolved

## Historical dashboard aggregate (not a current raw-export count)

The 2026-11-29 dependency-audit screenshot recorded **8 potential-vulnerability signals, 35 AI-anomaly signals and 10 Python packages**. The audit document names `dc82d79f837a399b56d82cef7be0a227ed081ade` (`shadow-gateway@0.2.0`) as its source baseline; however, the screenshot itself has no retained Socket scan ID, exact query/report configuration or timestamp, so that baseline cannot be proven to be the screenshot's precise scan identity. It cannot be proven to describe scan `3a1157d0…`, and its grouping/window semantics cannot be reconstructed from the screenshot alone.

Keep `8 / 35 / 10` as a historical dashboard observation only. Do not describe it as the current alert count and do not infer that it was a filtered view of the later raw export. The two data sets are **not directly comparable** until the original screenshot's scan ID and report settings are recovered.

## Evidence required for each finding

The raw export has been normalized into `socket-alert-register-2026-11-29.csv`. It preserves the stable Socket `alert.key` as the row identifier and contains one row for each of the 956 distinct keys, with package/version, category, severity, policy action, occurrence count, manifest files, file locations and the original `props` JSON. The `review_status` field is deliberately `OPEN` for every row until its own disposition is evidenced. The raw source JSON remains outside Git.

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

- 100% of the 956 stable alert keys in the retained scan register have an individual evidence-backed disposition, including the 47 potential-vulnerability, 332 AI/security, 520 other supply-chain-behavior and 57 license-category IDs. If a newer scan changes the keys, reconcile additions/removals rather than carrying forward old dispositions blindly.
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

The Alerts route and SBOM/report routes for both the previous snapshot and latest PR #30 scan initially returned Socket “Server Error” pages. A later read-only `socket scan view` retrieval recovered the raw scan export, and the read-only `socket scan report --fold=version --report-level=defer` call succeeded for the same scan. These are different report shapes and must not be counted as interchangeable.

### Supported read-only retrieval path

Socket's current documentation describes these read paths:

- `socket scan view <SCAN_ID> --json` retrieves raw scan data; requires the `full-scans:list` token scope.
- On Socket CLI v1.18.0, `socket scan report <SCAN_ID> --json --fold=none` returns policy alerts nested by ecosystem, package, version, file and line; the command help reports the `full-scans:list` scope and 1 quota unit. The scan report used in this reconciliation was folded by version.
- The official `POST /v0/orgs/{org_slug}/full-scans/{full_scan_id}/format/csv` endpoint exports all alerts with package details; it consumes 1 quota unit and requires authenticated API access. The CLI `view` route is preferable first because it is read-only and can preserve the raw finding payload.

At this check, `socket` CLI was not installed, `SOCKET_CLI_API_TOKEN` was absent, and no Socket CLI config file existed in the usual user locations. No API token was created, no credentials were read or printed, and no API access-control mechanism was bypassed. The dashboard's Free-plan access remained unchanged.

**Disposition at that time remained Open.** The export and report were later recovered as documented below. The zero-count daily aggregations do not replace a finding-level review and must not be used as a historical clearance.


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

The 47 potential-vulnerability alert IDs belong to two packages and four exported file/path rows: NumPy 2.5.5 has 30 stable IDs (28 in `numpy/f2py/capi_maps.py` in the cached source path, one duplicate source-path record for `numpy-2.5.5/numpy/f2py/capi_maps.py`, and one in vendored Meson's `regen_checker.py`); PyYAML 6.0.4 has 17 IDs in `yaml/constructor.py`. The raw JSON records 123 file/path occurrences for these 47 IDs. All 47 are `middle` severity in `supplyChainRisk`; Socket currently assigns them `action: ignore` via organization policy. That is an alert-suppression decision, not a technical fix or a false-positive disposition:

| Package / version | Source location | Socket description / triage |
|---|---|---|
| `numpy==2.5.5` (optional audio lock) | `numpy/f2py/capi_maps.py` | `.f2py_f2cmap` content is passed to `eval`; build-time arbitrary code execution is possible if an attacker can modify the mapping file. The supported optional-audio installation is now restricted to wheels only, so it cannot invoke NumPy source-build hooks. Shadow does not invoke F2PY or consume `.f2py_f2cmap`; residual risk remains if an operator bypasses the documented install path or manually runs F2PY against untrusted build inputs. |
| `numpy==2.5.5` (optional audio lock) | `vendored-meson/meson/mesonbuild/scripts/regen_checker.py` | Meson build helper unpickles `regeninfo.dump` / `coredata.dat` before constructing subprocess commands. The supported optional-audio install is now restricted to wheels only, preventing this source-build helper from running during installation. Shadow does not invoke Meson or build NumPy from source in its supported workflow; residual risk remains for manual source builds. |
| `pyyaml==6.0.4` (core lock; also used by LiteLLM) | `yaml/constructor.py` | `FullConstructor` / `UnsafeConstructor` support Python-specific YAML tags. Shadow's `load_yaml` uses `yaml.safe_load`; the user-added regression test passes against the exact locked PyYAML 6.0.4 and rejects `!!python/object/apply`. The only `yaml.load` use found in the managed LiteLLM runtime passes `_OpenAPISafeLoader`, a subclass of `yaml.SafeLoader`. A separate PyYAML sample (`examples/yaml-highlight/yaml_hl.py`) uses `full_load`, but it is an example and is not invoked by Shadow. No unsafe YAML loader was found in Shadow's code paths. |

The two NumPy source paths are in `requirements-audio.lock`; PyYAML is pinned in `requirements.lock`. These are exact lock matches. The audio installation commands in both operator guides now use `--only-binary=:all:` and the Linux/macOS/Windows CI jobs dry-run the exact audio lock with that constraint. The Linux dry run resolved all five locked audio packages from wheels only. The PyYAML application path has been tested at the exact pinned version. These mitigations close the supported install/load paths, but do not erase the upstream capabilities reported by Socket.

The AI-related export contains 332 distinct Socket alert IDs (`gptAnomaly` + `gptSecurity`) across 30 package identities (8 packages overlap between the two types). It has 296 `gptAnomaly` IDs (547 raw occurrences) and 36 `gptSecurity` IDs (44 occurrences). These are scanner assessments, not 332 confirmed vulnerabilities or malware incidents. The dominant groups include CFFI/NumPy build and code-generation helpers, cryptographic/serialization primitives, optional SDK integrations, plugin/extension loaders, and examples or documentation code. The previous source review covers representative high-signal call paths but does **not** individually close all 332 IDs. The package-by-package counts and the remaining review boundary are recorded in the 2026-11-30 reconciliation section below. All 956 alert IDs currently carry organization-policy `ignore`; that is suppression, not remediation.

**Reconciliation:** the historical dashboard aggregate (8 / 35 / 10) has no retained scan ID or report configuration and is associated with the earlier `dc82d79` audit baseline; it is not a second count for this raw scan. The read-only policy report for scan `3a1157d0…` uses `fold=version`, returns 122 package/version entries, sets `includeLicensePolicy=false`, and reports `healthy=true`. Those 122 package/version entries match exactly the 122 raw package/version identities that carry at least one alert. The policy report chooses a representative alert type per package/version and excludes license findings; all 122 entries have policy `ignore`. It is therefore a **policy summary**, not a count of stable alert IDs and not evidence that the scan is clean. See the 2026-11-30 reconciliation section for the exact unit mapping.

**Current disposition remains Open.** No finding is marked false positive or resolved solely from these counts. Next steps: finish call-path triage for the remaining AI security/anomaly flags; keep the source-build and unsafe-YAML mitigations covered by CI; request a fresh Socket scan and compare finding IDs after these changes. Do not change organization-wide alert policy or assume an `ignore` action means resolved. The raw JSON and API token remain outside Git.

## Additional AI/security call-path dispositions (2026-11-29)

The current `gptSecurity` and `gptAnomaly` notes were checked against the exact locked LiteLLM 1.111.0, FastAPI 0.165.0, Starlette 1.10.0, MCP 2.3.0, APScheduler 3.11.3, orjson 3.13.0, Polars 1.44.2 and python-multipart 0.0.34 files installed in the managed Python 3.12.16 runtime.

| Flagged area | Source-level/runtime evidence | Current Shadow disposition |
|---|---|---|
| CFFI code-generation `exec` helpers | The four CFFI signatures are in `cffi/_cffi_gen_src.py` and `cffi/setuptools_ext.py`, i.e. build/code-generation paths. The locked core runtime now installs all 112 platform-applicable packages from wheels only; the supported installer no longer runs these source-build hooks. | Mitigated for supported installation. No Shadow/LiteLLM runtime call to CFFI `FFI.verify`, `set_source` or code-generation APIs was found. |
| NumPy F2PY/Meson/build helpers | NumPy is audio-only, and both audio commands use hash-locked wheels only. The core runtime has no NumPy. | Mitigated for supported installation; manual source builds remain outside the supported path. |
| `orjson` slotted dataclass fallback | In `orjson 3.13.0` the fallback releases temporary attribute references before using raw pointers. The instance still owns its slot values, and the class's `__dataclass_fields__` mapping owns its `Field` metadata. A disposable runtime test serialized 10,000 `@dataclass(slots=True)` objects containing weak-referenceable values; every value remained alive during serialization and was released only after its owning dataclass and local reference were dropped. No `OPT_SERIALIZE_DATACLASS` use was found in LiteLLM, FastAPI or Starlette. FastAPI's `ORJSONResponse` uses only `OPT_NON_STR_KEYS | OPT_SERIALIZE_NUMPY`. | Static ownership warning not reproduced as a use-after-free; flagged dataclass path is not enabled by the current gateway call sites. Retain as an upstream monitoring item, not a confirmed Shadow vulnerability. |
| Polars pickle/object deserialization | LiteLLM imports Polars in CloudZero, FOCUS and Vantage reporting/export integrations. The locked LiteLLM source has no call to `DataFrame.deserialize`, Polars `read_ipc` or the flagged object-deserialization entry point. The imports are tied to the corresponding optional reporting/integration features; they are not part of the ordinary chat-completion path. | Optional feature surface only; no current default request path to the flagged deserializer identified. Revisit if Shadow enables/imports serialized Polars data or the reporting integrations. |
| APScheduler `import_jobs()` pickle | The flagged method is an explicit API for importing previously exported scheduler jobs. A search of the locked LiteLLM source found no call to `import_jobs()`. | Not reachable through the current Shadow/LiteLLM scheduler setup. Do not import untrusted APScheduler job exports in future features. |
| python-multipart legacy `multipart` shim | Starlette 1.10.0 first imports `python_multipart` and imports legacy `multipart` only if the canonical package is missing. The managed lock installs `python-multipart==0.0.34`, so the `multipart/__init__.py` sys.path-scanning compatibility shim is bypassed on the default path. Upstream's 0.0.34 threat model documents the trust boundary as request body/Content-Type untrusted and parser configuration/callbacks/upload directory trusted. | Legacy fallback path not used with the pinned runtime. Keep the canonical package installed and do not remove `python-multipart` while Starlette's form/file routes are present. |
| MCP server resource helper types | The Socket notes concern `mcp/server/mcpserver/resources/types.py`. No import of `mcp.server.mcpserver.resources` or that module path was found in the locked LiteLLM source; LiteLLM's MCP proxy uses its own server/operation modules and low-level protocol types. | No call path to the flagged resource helper in the current gateway. Revisit if a future feature constructs FastMCP `FileResource`/remote-resource objects. |
| Pygments formatter-from-file execution | The flagged API dynamically loads a user-supplied formatter file. No Pygments imports or formatter-loader call sites were found in the locked LiteLLM/Starlette/FastAPI source. | Not part of the current gateway request/runtime path. |
| FastAPI and Gunicorn example code | The flagged FastAPI password response and Gunicorn `exec` are in tutorial/example files, not imported by Shadow's runtime. The Shadow launcher starts LiteLLM directly and does not use Gunicorn. | Examples only; not a Shadow runtime path. |
| LiteLLM custom-auth sample | `custom_auth.py` is under `proxy/example_config_yaml`. The generated Shadow config does not set `general_settings.custom_auth` and no custom-auth plugin path is configured. | Sample configuration only; not active in the default gateway. Do not enable this sample as-is. |
| GigaChat SSRF/TLS behavior and Supabase/Athina telemetry | The relevant code resides in provider/callback integration modules. Shadow's provider catalog and generated runtime configuration do not enable GigaChat, Supabase, Athina or third-party telemetry callbacks. | Not enabled in the default gateway. Enabling one requires a dedicated review of URL validation, TLS verification, data minimization and explicit operator consent. |
| LiteLLM Rust `filter_by_access_groups` empty-intersection branch | In the exact 1.111.0 sdist, `router-core/src/access.rs` returns the original deployments when the caller's non-empty `allowed_models` contains neither the model name nor any of the model's declared `model_info.access_groups`. `resolve.rs` invokes this filter during ordinary alias/group resolution. The documented contract says access-group-only callers are narrowed to deployments in their groups; a key with group A can therefore retain deployments tagged only group B when the intersection is empty. The upstream `main` source still has the same branch at this check. | **Confirmed conditional upstream fail-open.** It requires a caller with non-empty, group-only model permissions and a deployment carrying non-matching `model_info.access_groups`. The generated Shadow config has only the unrestricted master key, no `DATABASE_URL`, no team/virtual-key workflow and no `model_info.access_groups`; `caller_fields()` therefore supplies no `allowed_models` restriction for its master-key path, taking the early unrestricted-admin branch. This is not reachable in the default Shadow configuration. Do not add group-restricted deployments or virtual keys to the supported configuration until LiteLLM fixes the empty-intersection behavior; track the upstream fix before adding DB/team/access-group support. |

The full core lock now resolves from wheels only on the Linux development machine (112 packages). The installer enforces `--only-binary=:all:` for both the UV and pip fallback paths; Linux/macOS/Windows CI and the reusable release gate now install the exact core lock with the same restriction. This also closes the CFFI source-build path for the supported installation and is stronger than a local-only check.

**Remaining AI/security triage:** the Rust access-group branch is source-confirmed as a conditional upstream fail-open, and PR #37 now rejects the unsupported database/group configuration before LiteLLM starts. The generated default configuration is not exposed to that branch. This is a compensating guard, not closure of all AI findings. The earlier source review is representative, not exhaustive: the 332 AI/security IDs still require complete key-by-key dispositions, including reachability and license/feature boundaries. The client-side PDF/CSV export warning is not part of Shadow's read-only `web-shadow` UI, but the upstream LiteLLM static frontend remains in its wheel and should be monitored. No organization-wide Socket `ignore` policy changes were made.

## LiteLLM upstream recheck and Shadow runtime guard (2026-11-30)

The exact PyPI source distributions for LiteLLM `1.111.0` and `1.111.1` were compared at `litellm/rust/crates/router-core/src/access.rs`. PyPI released `1.111.1` on 2026-11-29; its source still contains the same `filter_by_access_groups` behavior: when the allowed-group intersection is empty, the function returns the original deployment list. The file-level diff between the two release sdists is empty for this source file. A patch-only dependency update therefore does **not** close this finding.

Shadow now enforces the current product boundary at runtime. `shadow validate` and `shadow start` reject a configured `DATABASE_URL`/`database_url` or any non-empty `model_info.access_groups`, with a static explanation that does not print the configured URL or credentials. Regression tests verify the default single-user configuration remains accepted, each unsafe setting is rejected, validation catches a database URL from the private `.env`, and startup refuses access groups before launching LiteLLM.

This is a compensating product guard, not a fix to LiteLLM and not a claim that the full Socket scan is closed. Database-backed virtual keys, team scopes and shared multi-user deployment remain unsupported until an upstream fail-closed fix is verified against an exact release and Shadow adds dedicated positive/negative authorization E2E tests. The remaining Socket AI/security finding reconciliation and the dashboard/export count discrepancy remain open for the 1.0.0 gate.

## Exact scan-unit reconciliation and remaining dispositions (2026-11-30)

### Scan identity and package/alert units

The raw scan is `3a1157d0-8cb3-44c9-8c5b-4bc07b62fe3b`, repository `shadow`, branch `main`, commit `508fbca6399ec04ab063d8fec819eaf264e62906` (`docs(release): refresh 1.0.0 status after web milestone (#30)`), created `2026-11-29T21:32:43.264Z`. The raw JSON was retrieved with the read-only Socket CLI route `socket scan view <SCAN_ID> --json`.

| Unit | Raw export count | Meaning |
|---|---:|---|
| Package records | 2,797 | Repeated rows for packages appearing through different dependency/ancestor records; not a count of distinct dependencies |
| Unique package identities | 125 | Ecosystem + normalized package name + exact version: 118 PyPI and 7 npm |
| Unique package versions with at least one alert | 122 | Three of the 125 identities have no alerts: `fast-string-truncated-width@3.0.3`, `sisteransi@2.0.0` and `mdurl@0.1.2` |
| Raw alert occurrences | 8,213 | Alert occurrences across repeated package rows/files/paths; one stable alert key can occur multiple times |
| Unique stable alert keys | 956 | Deduplicated by Socket `alert.key`; each key maps to exactly one package/version and one alert type in this export |
| Severity | 661 low / 295 middle | No high/critical severity values in this scan snapshot; this does not establish absence of vulnerabilities outside this scan or future snapshots |
| Organization policy action | 956 `ignore` | All alerts are suppressed by organization policy; none is technically remediated by that policy value |

The 17 stable alert-key types reconcile exactly to 956:

| Alert type | Unique keys |
|---|---:|
| `gptAnomaly` | 296 |
| `urlStrings` | 189 |
| `filesystemAccess` | 94 |
| `networkAccess` | 59 |
| `shellAccess` | 56 |
| `usesEval` | 50 |
| `potentialVulnerability` | 47 |
| `gptSecurity` | 36 |
| `hasNativeCode` | 34 |
| `envVars` | 25 |
| `unidentifiedLicense` | 21 |
| `copyleftLicense` | 14 |
| `nonpermissiveLicense` | 14 |
| `installScripts` | 8 |
| `gptDidYouMean` | 5 |
| `ambiguousClassifier` | 4 |
| `licenseException` | 4 |
| **Total** | **956** |

The types map to 899 `supplyChainRisk` IDs and 57 `license` IDs. The 332 AI/security IDs are 296 `gptAnomaly` plus 36 `gptSecurity`; the 47 potential-vulnerability IDs are separate. The remaining 520 IDs are behavior/capability signals (`urlStrings`, filesystem/network/shell access, `usesEval`, native code, environment access, install scripts and typo-similarity hints). A capability flag is not, by itself, a vulnerability or evidence of malicious behavior.

### Why the Socket policy report says 122 and `healthy=true`

A read-only `socket scan report <SCAN_ID> --json --fold=version --report-level=defer` call succeeded against the **same** scan ID. Its metadata was `fold=version`, `reportLevel=defer`, `includeLicensePolicy=false`, `healthy=true`. It returned 122 entries: 5 npm and 117 PyPI package/version pairs. Those 122 pairs match exactly the 122 raw package identities that have at least one alert; it returns none of the three no-alert packages.

The folded report exposes nine representative signal types: 56 filesystem-access, 25 gpt-anomaly, 15 environment-variable, 10 URL-string, 5 gpt-security, 4 network-access, 3 native-code, 2 typo-similarity and 2 shell-access entries. It chooses one representative type per package/version and omits license policy because `includeLicensePolicy=false`. All 122 rows have policy `ignore`.

Therefore the following are different, simultaneously correct measurements of the same scan:

- 956 stable alert IDs (`alert.key`) in the raw export;
- 8,213 raw alert/file/package-row occurrences;
- 122 package/version rows in the folded policy report;
- `healthy=true` under a policy report where every visible alert is `ignore` and license policy is disabled.

`healthy=true` is not a clean vulnerability assessment. The folded report is useful to corroborate the flagged package/version set, but it cannot replace the 956-row alert register or the license review.

### Historical 8 / 35 / 10 screenshot

The old dashboard screenshot is recorded in the audit work begun on baseline `dc82d79f837a399b56d82cef7be0a227ed081ade` on 2026-11-29. The evidence retained with that screenshot has no scan ID, exact report name/query, grouping level or timestamp. The later raw scan is a different identified snapshot on commit `508fbca`.

It is tempting to attribute the old `8 potential / 35 AI-anomaly / 10 packages` counts to a different grouping or older dependency state, but the missing scan ID and report settings prevent proving that. Keep the old screenshot values as historical, and the raw scan values as the exact 2026-11-29 scan results. Do not claim the difference is fully resolved until the original dashboard scan/report identity is recovered or Socket confirms the aggregation semantics.

### AI/security package coverage (332 stable IDs across 30 package identities)

The exact package split is:

| Ecosystem | Package | Version | `gptAnomaly` IDs | `gptSecurity` IDs | Combined |
|---|---|---:|---:|---:|---:|
| PyPI | `anyio` | 4.16.0 | 2 | 0 | 2 |
| PyPI | `apscheduler` | 3.11.3 | 0 | 2 | 2 |
| PyPI | `backports-zstd` | 1.8.0 | 1 | 0 | 1 |
| PyPI | `botocore` | 1.44.11 | 2 | 0 | 2 |
| PyPI | `cffi` | 2.1.1 | 104 | 0 | 104 |
| PyPI | `cryptography` | 50.0.2 | 19 | 0 | 19 |
| PyPI | `fastapi` | 0.165.0 | 3 | 1 | 4 |
| PyPI | `fsspec` | 2026.9.0 | 2 | 0 | 2 |
| PyPI | `gunicorn` | 23.0.0 | 0 | 1 | 1 |
| PyPI | `hf-xet` | 1.8.0 | 2 | 0 | 2 |
| PyPI | `huggingface-hub` | 2.4.0 | 8 | 0 | 8 |
| PyPI | `jinja2` | 3.1.6 | 2 | 0 | 2 |
| PyPI | `litellm` | 1.111.0 | 16 | 3 | 19 |
| PyPI | `mcp` | 2.3.0 | 4 | 2 | 6 |
| PyPI | `msal` | 1.39.0 | 1 | 0 | 1 |
| PyPI | `numpy` | 2.5.5 | 71 | 19 | 90 |
| PyPI | `orjson` | 3.13.0 | 3 | 1 | 4 |
| PyPI | `polars-runtime-32` | 1.44.2 | 7 | 2 | 9 |
| PyPI | `prompt-toolkit` | 3.0.53 | 2 | 0 | 2 |
| PyPI | `pygments` | 2.21.0 | 3 | 2 | 5 |
| PyPI | `pynacl` | 1.6.2 | 1 | 0 | 1 |
| PyPI | `python-multipart` | 0.0.34 | 0 | 2 | 2 |
| PyPI | `pywin32` | 312 | 35 | 0 | 35 |
| PyPI | `pyyaml` | 6.0.4 | 2 | 1 | 3 |
| PyPI | `sniffio` | 1.3.1 | 1 | 0 | 1 |
| PyPI | `soundfile` | 0.14.0 | 1 | 0 | 1 |
| PyPI | `tiktoken` | 0.14.0 | 1 | 0 | 1 |
| PyPI | `typing-inspection` | 0.4.5 | 1 | 0 | 1 |
| PyPI | `uvloop` | 0.23.0 | 1 | 0 | 1 |
| npm | `yaml` | 2.9.1 | 1 | 0 | 1 |
| **Total** | **30 package identities** |  | **296** | **36** | **332** |

Eight package identities overlap between the two AI alert types (`fastapi`, `litellm`, `mcp`, `numpy`, `orjson`, `polars-runtime-32`, `pygments` and `pyyaml`). The table is a complete count-to-package map, not a complete vulnerability disposition. Socket note text, confidence and risk scores are heuristic evidence to investigate, not proof by themselves.

The previous source review already provides evidence for selected call paths, with these boundaries:

- **Supported-install mitigations:** CFFI build/code-generation `exec` helpers are not invoked by Shadow, and exact core-lock packages are installed from hash-verified wheels only. NumPy is optional-audio-only and its supported install is wheel-only, so its F2PY/Meson source-build hooks do not run in supported installation. Manual source builds remain outside this supported path.
- **Default-unconfigured LiteLLM features:** Athina/Supabase logging callbacks, GigaChat file ingestion, custom-auth example plugins, and the conditional Model Access Groups filter are upstream capabilities, not enabled by the generated Shadow configuration or the current provider catalog. PR #37 now blocks database-backed keys/groups before startup because the pinned upstream filter has a conditional empty-intersection fail-open. These are not blanket declarations that the upstream code is safe.
- **Examples or optional helper surfaces reviewed:** FastAPI/Gunicorn tutorial code, MCP examples/resource helpers, APScheduler `import_jobs`, Pygments formatter-from-file loading and the PyYAML highlight example are not called by the current default Gateway request path. Keep those features disabled unless they receive their own trust-boundary review.
- **Conditional paths still needing explicit reachability/evidence:** Hugging Face extension/LFS helpers and tokenizer downloads, fsspec protocol adapters, AnyIO process workers, botocore plugin loading, MSAL/Azure credential flows, Polars serialization/FFI plugins, prompt-toolkit system-command toolbar, Windows pywin32 shell/COM helpers, cryptography RSA recovery helpers, hf-xet local simulation/parsing surfaces and the npm YAML reviver callbacks. These libraries provide legitimate capabilities, but the affected path must be tied to the exact call site and user-controlled input before closing any individual key.
- **Potential privacy/security impact:** LiteLLM's optional Athina/Supabase callbacks can transmit request/response or user metadata if configured; GigaChat accepts upload/download URLs and has TLS choices; Hugging Face extensions can install and execute third-party code. Shadow's default configuration does not activate these features, but any future enablement must be explicit, authenticated and separately reviewed.

No broad statement that all 332 AI/security keys are false positives or resolved is supported. The key register keeps them open until each ID's source location, exact path, trigger/permissions, reachability and disposition are recorded.

### License-category reconciliation (57 IDs across 23 package identities)

The raw export contains 57 `license` category IDs: 14 `copyleftLicense`, 14 `nonpermissiveLicense`, 21 `unidentifiedLicense`, 4 `ambiguousClassifier` and 4 `licenseException`. They are all low severity in this scan. The policy report above excluded license policy (`includeLicensePolicy=false`), so its 122 entries cannot be used as a license count.

All 23 package identities named by these license IDs are present in `THIRD_PARTY_NOTICES.md`; this checks inventory coverage only, not a legal approval. Some results are metadata/classifier ambiguity or file-level license marks from test/vendor sources (for example, BSD/ISC/MIT metadata with a low-confidence unidentified/classifier alert; GPL markers in Pygments test fixtures; MPL/GPL marks in Botocore tests or vendored uvloop files). Other signals do correspond to licenses that need visible obligations: MPL-2.0 package/source coverage (including certifi, orjson and tqdm), LGPL content in `pywin32`/`soundfile`, and optional-audio NumPy's many bundled/vendor license texts including `LicenseRef-PrimeUI-Commercial-per-Developer`. The optional-audio lock remains opt-in and LGPL redistribution conditions remain documented.

Do not convert these 57 IDs into 57 prohibited dependencies, nor clear them simply because a package-level notice row exists. The remaining task is file/artifact-level mapping: determine whether each flagged license file is actually shipped in the relevant wheel/npm tarball, whether it is covered by the selected package license expression or a separate bundled component, and what notice/source/replaceability obligation applies to the exact redistributable artifact. Any commercial-use uncertainty must remain open for legal review; Socket's `ignore` policy is not a license grant.

The 23 identities are: `botocore`, `certifi`, `charset-normalizer`, `dnspython`, `fastuuid`, `gunicorn`, `jinja2`, `jiter`, `numpy`, `orjson`, `pycparser`, `pydantic`, `pydantic-core`, `pydantic-settings`, `pygments`, `pynacl`, `python-dateutil`, `pywin32`, `soundfile`, `tqdm`, `typing-inspection`, `urllib3` and `uvloop`. The full original classifier/license evidence for each key is retained in the register's `props_json` column.

### Remaining 520 behavior/capability signals

The other 520 stable IDs comprise 189 URL-string, 94 filesystem-access, 59 network-access, 56 shell-access, 50 `usesEval`, 34 native-code, 25 environment-variable, 8 install-script and 5 typo-similarity signals. Most are descriptive capability detections, not vulnerability verdicts. The new CSV preserves the exact package/file/range and `props` for each. These 520 keys are not individually closed by the source-level sample review above. Prioritize unexpected install scripts, externally controlled command/path/URL inputs, secrets or response data crossing trust boundaries, and native/build execution. Retain benign SDK primitives with evidence tied to exact package files and the features Shadow actually enables.

### Register and release gate

`socket-alert-register-2026-11-29.csv` contains 956 rows plus its header. Each row is keyed by the original Socket `alert.key`; it records ecosystem, package/version, exact alert type/category/severity, organization policy action, count of raw occurrences, manifest-file set, file locations, serialized original `props`, and `review_status=OPEN`. All 956 rows remain open intentionally. The raw JSON and token are not committed.

The historical screenshot's old 8/35/10 aggregate is not marked reconciled to a specific scan. The current raw scan's 956 keys have been counted and normalized; representative source review and compensating controls exist, but complete per-key AI/security, behavior and license dispositions remain unfinished. A later `main` scan was listed on 2026-11-30 at `04:03:17Z` for commit `3a8865f…` (`6f127244-a3f5-4073-9ea4-6328477f558b`) with `scan_state=pending` and no cached result at that observation; recheck it after Socket completes it and compare alert-key additions/removals against this register. Do not close the 1.0.0 Socket gate until the 956 keys are individually dispositioned, the license/artifact obligations are reviewed, and a post-mitigation scan has been reconciled. No organization-wide policy change is part of this work.
