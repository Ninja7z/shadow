**Snapshot:** current post-trim Socket scan retrieved 2026-11-30; register regenerated from the raw export and reconciled 2026-12-01
**State:** all 911 current stable alert keys are recorded; every row remains OPEN pending individual evidence-based disposition
**Current scan:** `9ee03f2d-2917-439d-a129-820843f7f7a9` (repository `shadow`, branch `security/minimal-proxy-runtime-trim`, immediately before PR #40 merge)
**Current register:** [`socket-alert-register-2026-11-30.csv`](socket-alert-register-2026-11-30.csv), one row per current stable alert key, reproducible with `scripts/socket_export_ledger.py`
**Historical baseline:** scan `3a1157d0-8cb3-44c9-8c5b-4bc07b62fe3b` and its 956-row ledger [`socket-alert-register-2026-11-29.csv`](socket-alert-register-2026-11-29.csv) are retained as the pre-trim comparison
**Raw source:** both raw JSON exports and the API token remain outside Git; committed CSVs are normalized evidence indices, not the raw exports
**Release relevance:** mandatory gate before the 1.0.0 stable tag; a recorded finding is not a resolved finding

## Current post-trim scan — 2026-11-30 export, reconciled 2026-12-01

The fresh scan was generated from the dependency-trim branch immediately before PR #40 merged. Rebuilding the ledger directly from the retained raw scan-view JSON yields **2,770 package records, 116 unique package identities, 8,127 alert occurrences and 911 unique alert keys**. The ledger has 905 PyPI and 6 npm alert rows; those are ecosystem record counts, not unique package-name counts.

| Measure | Current export |
|---|---:|
| Raw package records | 2,770 |
| Unique package identities | 116 |
| Alert occurrences | 8,127 |
| Unique alert keys | 911 |
| `potentialVulnerability` | 47 |
| `gptAnomaly` | 288 |
| `gptSecurity` | 34 |
| AI/security total (`gptAnomaly` + `gptSecurity`) | 322 |
| License-category alert keys | 57 |
| Other supply-chain behavior/capability keys | 485 |
| Severity | 633 low, 278 middle; no high/critical severity values in this export |

All 911 keys currently carry `policy_action=ignore` from `org-policy`; all 911 ledger rows remain `review_status=OPEN`. This is policy suppression, not remediation, false-positive review or a clean scan. The raw report's `healthy=true` is a policy-filtered report result and must not be interpreted as a clean raw scan.

### Current 47 potential-vulnerability IDs — source and call-path review

All 47 `potentialVulnerability` stable keys in the current 911-row register now have a source-signature crosswalk in [`socket-potential-vulnerability-dispositions-2026-11-30.csv`](socket-potential-vulnerability-dispositions-2026-11-30.csv). The review preserves every Socket `alert_key` and maps each one to the exact package/version/file evidence group; alerts sharing the same source-signature were reviewed together against that common source path.

| Evidence group | Current IDs | Source risk | Shadow disposition |
|---|---:|---|---|
| `NUMPY_F2PY_EVAL` | 29 | NumPy 2.5.5 F2PY evaluates `.f2py_f2cmap` during source-build/code-generation work. | NumPy is absent from the core lock and present only in the opt-in audio lock. Supported audio installation is hash-locked and wheel-only (`--only-binary=:all:`); Linux, Windows and macOS CI dry-run the exact lock with that restriction. Manual/source builds remain unsupported. |
| `NUMPY_MESON_PICKLE` | 1 | NumPy's vendored Meson `regen_checker.py` unpickles build metadata during source builds. | Same optional-audio wheel-only boundary. The supported Gateway install does not build NumPy from source or invoke Meson. |
| `PYYAML_UNSAFE_CONSTRUCTORS` | 17 | PyYAML 6.0.4 contains generic `FullConstructor` / `UnsafeConstructor` handlers for Python-specific YAML tags. | Shadow config parsing uses `yaml.safe_load`; the only `yaml.load` call found in the exact LiteLLM 1.111.0 runtime uses `_OpenAPISafeLoader`, a `yaml.SafeLoader` subclass. The regression test verifies that `!!python/object/apply` is rejected with `ConstructorError`. |

These are **documented, scoped dispositions**, not declarations that the upstream capabilities are false positives or that the package alerts have disappeared. The original 911-row register deliberately remains `OPEN`; organization policy remains unchanged. NumPy's source-build risk remains relevant to manual installation paths that bypass the supported wheel-only procedure, and PyYAML still exposes unsafe constructors to other callers. The sidecar records the evidence and mitigation boundary for all 47 current stable keys.

### Current 34 GPT-security IDs — source and reachability review

All 34 current `gptSecurity` stable keys now have a per-key source/reachability crosswalk in [`socket-gpt-security-dispositions-2026-11-30.csv`](socket-gpt-security-dispositions-2026-11-30.csv). The review retains each original key and records the scanner note, package path, the actual Gateway call path (or lack of one), and the control or residual-risk boundary.

| Evidence group | IDs | Source review / Gateway boundary |
|---|---:|---|
| APScheduler `import_jobs()` | 2 | Pickle import capability exists upstream; no call to `import_jobs()` was found in pinned LiteLLM 1.111.0 or Shadow. |
| FastAPI and Gunicorn examples | 2 | Password-echo tutorial and `exec()` settings loader are upstream examples, not imported by Shadow; Shadow launches LiteLLM directly and does not use Gunicorn. |
| LiteLLM custom-auth example | 3 | The example accepts a master-key-derived suffix. LiteLLM loads `general_settings.custom_auth` in the proxy and invokes it instead of normal API-key auth. Shadow now blocks `general_settings.custom_auth` whenever its value is not `None` (including an empty string) in `validate` and `start`, before launching LiteLLM. |
| MCP resource helper types | 2 | Flagged helper module is not imported by pinned LiteLLM; Vertex `_GeminiFileResource` response types are unrelated. |
| NumPy optional-audio paths | 19 | MathJax documentation asset, benchmark helper, F2PY and Meson build tools are in optional NumPy 2.5.5, absent from core lock. F2PY/Meson source-build hooks are excluded from supported installation by hash-locked wheel-only audio setup; remaining package assets/helpers have no Gateway call path. |
| orjson dataclass fallback | 1 | Gateway uses ORJSONResponse, but current FastAPI options do not enable `OPT_SERIALIZE_DATACLASS`; keep as upstream monitoring item. |
| Pygments formatter execution | 2 | Formatter-from-file `exec()` is not imported or invoked by the locked Gateway runtime. |
| python-multipart legacy shim | 2 | Starlette 1.10.0 imports canonical `python_multipart` first; legacy shim is only a ModuleNotFoundError fallback and is bypassed with locked 0.0.34 installed. |
| PyYAML example | 1 | `yaml-highlight` uses `full_load` in an upstream example; Shadow and LiteLLM Gateway loaders use SafeLoader-based APIs. |

These are per-key source/reachability reviews, **not assertions that upstream code has been removed or all alerts are false positives**. The LiteLLM custom-auth path is actively blocked by a new Shadow runtime guard. NumPy is optional and manual source builds remain unsupported. The original 911-row alert ledger remains OPEN for every key; organization policy is unchanged. The separate sidecar documents evidence without altering raw Socket status.

### Before/after key reconciliation

Comparing the old 956-key scan-view ledger with the new 911-key ledger by stable `alert_key` gives **45 removed keys and zero new keys**. The 45 removed keys are attributable to the merged dependency-scope cleanup (PR #40): `polars-runtime-32` 15, `msal` 7, `azure-identity` 5, `azure-core` 5, `polars` 4, `azure-storage-blob` 4, `msal-extensions` 3, `isodate` 1 and `pyroscope-io` 1. They comprised 28 low and 17 middle-severity supply-chain signals. The exact current 911-key ledger is the active review queue; the older 956-key ledger remains immutable historical evidence.

## Historical dashboard aggregate (not the raw scan count)

The 2026-11-29 dashboard screenshot recorded **8 potential-vulnerability signals, 35 AI-anomaly signals and 10 Python packages**. It did not retain the scan ID, exact report query, time window or policy filter. Do not treat those numbers as a filtered view of the later raw export.

## Historical raw scan counts — scan `3a1157d0…`, 2026-11-29

| Measure | Export result |
|---|---:|
| Raw package records | 2,797 |
| Unique package identities | 125 |
| Unique npm / PyPI packages | 7 / 118 |
| Alert occurrences | 8,213 |
| Unique alert keys | 956 |
| `potentialVulnerability` | 47 |
| `gptAnomaly` | 296 |
| `gptSecurity` | 36 |
| License-category alert keys | 57 |
| Severity | 661 low, 295 middle; no high/critical severity values in this export |

All 956 historical alert keys carried `policy_action=ignore` from `org-policy`. That was organization-policy suppression, not remediation, false-positive review or a clean scan.

## Evidence required for each finding

Use the current 911-row `socket-alert-register-2026-11-30.csv` as the active review queue and preserve each original stable `alert_key`. The 956-row `socket-alert-register-2026-11-29.csv` is retained only as the historical pre-trim baseline. The generator rebuilds one row per distinct key from the raw scan-view JSON, aggregating package-record occurrences, manifests and file locations without treating repeated occurrences as separate findings.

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

- 100% of the 911 current stable alert keys have an individual package/version/location and a documented disposition, including 47 potential-vulnerability, 322 AI/security, 485 other supply-chain behavior/capability and 57 license-category IDs. The historical 956-key scan remains retained for comparison. A new scan requires a fresh key-by-key delta review.
- No unresolved critical/high vulnerability, malware or confirmed malicious behavior remains.
- Any expected SDK behavior or false positive has a source-level explanation tied to the exact locked version and reachable code path.
- Every remediation has a regression test or a recorded reason why a test is not applicable.
- The final scan/export and disposition table are retained with the release evidence.

The dependency advisory audits and `THIRD_PARTY_NOTICES.md` validator are complementary controls. They do not replace this Socket finding-level review.


## Historical dashboard corroboration and export attempt (2026-11-29)

The authenticated Socket dashboard was revisited with the repository selector set to `shadow` and the latest PR #30 scan ID `3a1157d0-8cb3-44c9-8c5b-4bc07b62fe3b`.

| Dashboard view | Observed result | What it does / does not establish |
|---|---|---|
| Top 25 CWE report | 0 occurrences in all 25 CWE categories; Socket Alert Database timestamp 22:55 on 2026-11-29; report description uses the last 24 hours | No recent CWE alert occurrences in this aggregation window. Not a historical disposition of the 8 earlier potential-vulnerability signals. |
| OWASP Top 10 report | 0 occurrences in all 10 OWASP categories; timestamp 22:56 on 2026-11-29; report description uses the previous day | No occurrences in this aggregation window. Not proof that the old findings are resolved. |
| Reachability report | “No reachability data available”; timestamp 22:55 | No reachability conclusion can be drawn. In particular, this must not be interpreted as “unreachable” or “not vulnerable”. |
| Dependency inventory | 125 packages (119 direct, 6 transitive) in the dashboard snapshot | Package health scores are separate dimensions. For example `pygments@2.21.0` had overall 70 but vulnerability 100; `anyio@4.16.0` had overall 90 and vulnerability 100. Overall score is not a vulnerability count. |

This section records an earlier dashboard-only attempt. The Alerts route and SBOM/report routes returned Socket “Server Error” pages, while aggregate reports and the dependency inventory remained accessible. No alert row or stable finding ID could be recovered from those views. The raw scan-view JSON was later retrieved successfully through the Socket CLI; that later recovery and the normalized register are documented below.

### Read-only retrieval paths documented during that attempt

Socket's current documentation describes these read paths:

- `socket scan view <SCAN_ID> --json` retrieves raw scan data; requires the `full-scans:list` token scope.
- `socket scan report <SCAN_ID> --json --fold=none` returns security-policy alerts nested by ecosystem, package, version, file and line; requires `full-scans:list` and `security-policy:read`, and consumes 2 quota units.
- The official `POST /v0/orgs/{org_slug}/full-scans/{full_scan_id}/format/csv` endpoint exports all alerts with package details; it consumes 1 quota unit and requires authenticated API access. The CLI `view` route is preferable first because it is read-only and can preserve the raw finding payload.

At the time of that check, the `socket` CLI was not installed, `SOCKET_CLI_API_TOKEN` was absent, and no Socket CLI config file existed in the usual user locations. This was an earlier state: the token was later supplied locally and used only for the documented read-only scan-view retrieval. Its contents were not printed, committed or persisted as a default CLI configuration.

That historical dashboard-only state is superseded by the successful CLI retrieval documented below and the committed 956-row register. The finding-level gate remains open because the rows still require individual disposition; zero-count Active views or policy-filtered reports are not remediation. Do not approve the 1.0.0 stable tag based on dashboard aggregates alone.


During the earlier pre-retrieval settings check, Socket Settings → Integrations → API Tokens displayed **“No API tokens”** and **“No OAuth applications connected”**. A token was subsequently supplied locally for the read-only CLI request documented below; it was not persisted in the CLI configuration or committed.

## Raw scan export recovered (2026-11-29)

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

## Additional AI/security call-path dispositions (2026-11-29)

The current `gptSecurity` and `gptAnomaly` notes were checked against the exact locked LiteLLM 1.111.0, FastAPI 0.165.0, Starlette 1.10.0, MCP 2.3.0, APScheduler 3.11.3, orjson 3.13.0, Polars 1.44.2 and python-multipart 0.0.34 files installed in the managed Python 3.12.16 runtime.

| Flagged area | Source-level/runtime evidence | Current Shadow disposition |
|---|---|---|
| CFFI code-generation `exec` helpers | The four CFFI signatures are in `cffi/_cffi_gen_src.py` and `cffi/setuptools_ext.py`, i.e. build/code-generation paths. The locked core runtime now installs all 103 platform-applicable packages from wheels only; the supported installer no longer runs these source-build hooks. | Mitigated for supported installation. No Shadow/LiteLLM runtime call to CFFI `FFI.verify`, `set_source` or code-generation APIs was found. |
| NumPy F2PY/Meson/build helpers | NumPy is audio-only, and both audio commands use hash-locked wheels only. The core runtime has no NumPy. | Mitigated for supported installation; manual source builds remain outside the supported path. |
| `orjson` slotted dataclass fallback | In `orjson 3.13.0` the fallback releases temporary attribute references before using raw pointers. The instance still owns its slot values, and the class's `__dataclass_fields__` mapping owns its `Field` metadata. A disposable runtime test serialized 10,000 `@dataclass(slots=True)` objects containing weak-referenceable values; every value remained alive during serialization and was released only after its owning dataclass and local reference were dropped. No `OPT_SERIALIZE_DATACLASS` use was found in LiteLLM, FastAPI or Starlette. FastAPI's `ORJSONResponse` uses only `OPT_NON_STR_KEYS | OPT_SERIALIZE_NUMPY`. | Static ownership warning not reproduced as a use-after-free; flagged dataclass path is not enabled by the current gateway call sites. Retain as an upstream monitoring item, not a confirmed Shadow vulnerability. |
| Polars pickle/object deserialization | The original report traced these alerts to LiteLLM CloudZero, FOCUS and Vantage reporting/export integrations, not the ordinary chat path. The PR #40 cleanup removed `polars` and `polars-runtime-32` from the default Shadow lock because the 48-deployment config has no such reporting integration. | Removed from the default runtime. The old export attributed 19 unique IDs / 43 occurrences to these two packages; those findings are absent from the default dependency set. Revisit only if Shadow explicitly adds these reporting integrations. |
| APScheduler `import_jobs()` pickle | The flagged method is an explicit API for importing previously exported scheduler jobs. A search of the locked LiteLLM source found no call to `import_jobs()`. | Not reachable through the current Shadow/LiteLLM scheduler setup. Do not import untrusted APScheduler job exports in future features. |
| python-multipart legacy `multipart` shim | Starlette 1.10.0 first imports `python_multipart` and imports legacy `multipart` only if the canonical package is missing. The managed lock installs `python-multipart==0.0.34`, so the `multipart/__init__.py` sys.path-scanning compatibility shim is bypassed on the default path. Upstream's 0.0.34 threat model documents the trust boundary as request body/Content-Type untrusted and parser configuration/callbacks/upload directory trusted. | Legacy fallback path not used with the pinned runtime. Keep the canonical package installed and do not remove `python-multipart` while Starlette's form/file routes are present. |
| MCP server resource helper types | The Socket notes concern `mcp/server/mcpserver/resources/types.py`. No import of `mcp.server.mcpserver.resources` or that module path was found in the locked LiteLLM source; LiteLLM's MCP proxy uses its own server/operation modules and low-level protocol types. | No call path to the flagged resource helper in the current gateway. Revisit if a future feature constructs FastMCP `FileResource`/remote-resource objects. |
| Pygments formatter-from-file execution | The flagged API dynamically loads a user-supplied formatter file. No Pygments imports or formatter-loader call sites were found in the locked LiteLLM/Starlette/FastAPI source. | Not part of the current gateway request/runtime path. |
| FastAPI and Gunicorn example code | The flagged FastAPI password response and Gunicorn `exec` are in tutorial/example files, not imported by Shadow's runtime. The Shadow launcher starts LiteLLM directly and does not use Gunicorn. | Examples only; not a Shadow runtime path. |
| LiteLLM custom-auth sample | `custom_auth.py` is under `proxy/example_config_yaml`; LiteLLM 1.111.0 loads `general_settings.custom_auth` from YAML and calls it instead of the normal `user_api_key_auth` path. The sample accepts `LITELLM_MASTER_KEY` with a fixed `-1234` suffix. | The default config does not enable it, and Shadow now rejects `general_settings.custom_auth` whenever its value is not `None` (including an empty string) in both `shadow validate` and `shadow start`, before LiteLLM launches. The callback path and configured value are not echoed in the error. This blocks the flagged sample from the supported Gateway setup; it does not remove LiteLLM’s upstream custom-auth capability. |
| GigaChat SSRF/TLS behavior and Supabase/Athina telemetry | The relevant code resides in provider/callback integration modules. Shadow's provider catalog and generated runtime configuration do not enable GigaChat, Supabase, Athina or third-party telemetry callbacks. | Not enabled in the default gateway. Enabling one requires a dedicated review of URL validation, TLS verification, data minimization and explicit operator consent. |
| LiteLLM Rust `filter_by_access_groups` empty-intersection branch | In the exact 1.111.0 sdist, `router-core/src/access.rs` returns the original deployments when the caller's non-empty `allowed_models` contains neither the model name nor any of the model's declared `model_info.access_groups`. `resolve.rs` invokes this filter during ordinary alias/group resolution. The documented contract says access-group-only callers are narrowed to deployments in their groups; a key with group A can therefore retain deployments tagged only group B when the intersection is empty. The upstream `main` source still has the same branch at this check. | **Confirmed conditional upstream fail-open.** It requires a caller with non-empty, group-only model permissions and a deployment carrying non-matching `model_info.access_groups`. The generated Shadow config has only the unrestricted master key, no `DATABASE_URL`, no team/virtual-key workflow and no `model_info.access_groups`; `caller_fields()` therefore supplies no `allowed_models` restriction for its master-key path, taking the early unrestricted-admin branch. This is not reachable in the default Shadow configuration. Do not add group-restricted deployments or virtual keys to the supported configuration until LiteLLM fixes the empty-intersection behavior; track the upstream fix before adding DB/team/access-group support. |

The full core lock now resolves from wheels only on the Linux development machine (112 packages). The installer enforces `--only-binary=:all:` for both the UV and pip fallback paths; Linux/macOS/Windows CI and the reusable release gate now install the exact core lock with the same restriction. This also closes the CFFI source-build path for the supported installation and is stronger than a local-only check.

**Remaining AI/security triage:** the Rust access-group branch is now source-confirmed and documented as a conditional upstream fail-open; the standard Shadow configuration is not exposed because it has no DB-backed restricted keys, teams or access-group-tagged deployments. A regression test now protects that default boundary. Track the upstream fix before adding those features. The client-side PDF/CSV export warning is not part of Shadow's read-only `web-shadow` UI, but the upstream LiteLLM static frontend remains in its wheel and should be monitored. All AI findings remain scanner assessments; no organization-wide Socket `ignore` policy changes were made.

## LiteLLM upstream recheck and Shadow runtime guard (2026-11-30)

The exact PyPI source distributions for LiteLLM `1.111.0` and `1.111.1` were compared at `litellm/rust/crates/router-core/src/access.rs`. PyPI released `1.111.1` on 2026-11-29; its source still contains the same `filter_by_access_groups` behavior: when the allowed-group intersection is empty, the function returns the original deployment list. The file-level diff between the two release sdists is empty for this source file. A patch-only dependency update therefore does **not** close this finding.

Shadow now enforces the current product boundary at runtime. `shadow validate` and `shadow start` reject a configured `DATABASE_URL`/`database_url`, any non-empty `model_info.access_groups`, or `general_settings.custom_auth` whenever its value is not `None` (including an empty string). Custom auth is blocked because LiteLLM loads the configured callback and invokes it in place of the standard API-key authentication path. Errors are static and do not print configured URLs, callback paths or credentials. Regression tests verify the default single-user configuration remains accepted and each unsupported setting is rejected before LiteLLM launches.

This is a compensating product guard, not a fix to LiteLLM and not a claim that the full Socket scan is closed. Database-backed virtual keys, team scopes, non-empty access groups and user-defined authentication callbacks remain unsupported until upstream behavior is verified against an exact release and Shadow adds dedicated positive/negative authorization E2E tests. The remaining Socket AI/security finding reconciliation and the dashboard/export count discrepancy remain open for the 1.0.0 gate.


## Reconciliation ledger and count semantics (2026-11-30)

The cached raw `scan view` response for scan `3a1157d0-8cb3-44c9-8c5b-4bc07b62fe3b` contains 2,797 package records, 125 unique package identities, 8,213 alert occurrences and 956 unique alert keys. The key breakdown is 47 `potentialVulnerability`, 296 `gptAnomaly`, 36 `gptSecurity`, and 577 IDs across the remaining Socket alert types.

The register is regenerated with:

```bash
python3 scripts/socket_export_ledger.py /path/to/socket-scan-view.json docs/project/socket-alert-register-2026-11-29.csv --summary /tmp/socket-alert-summary.json
```

The CSV has 956 rows and preserves the stable alert key, ecosystem, scoped package name, exact version, alert type/category/severity, policy action/source, occurrence count, unique package-record ID count, all manifest files, all file locations, representative props and every distinct props variant. The representative `props_json` selects the most informative non-empty variant; `props_variants_json` retains all variants in source order. This matters for one duplicated `requests==2.34.2` environment-variable finding whose two package records carry different props objects. The raw JSON and API token remain outside Git; the normalized 956-row CSV is committed as an auditable review queue.

All 956 keys have `policy_action=ignore` from `org-policy`; every `review_status` remains `OPEN`. The old dashboard figures (8 potential-vulnerability / 35 AI-anomaly / 10 packages) are a historical screenshot without scan ID/query metadata and cannot be numerically compared to the raw export. The CLI's `scan report` defaults to `warn` and `error`, whereas `scan view` includes ignored actions; folding and time windows also change report counts. The relationship between 8/35 and 47/332 is **not established**.

The full Socket gate remains open: review the 577 non-AI/non-potential IDs by type and package, finish evidence-level dispositions for all 332 AI IDs and 47 potential-vulnerability IDs, and obtain a same-scan dashboard/report comparison with matching time window, policy level and grouping before declaring the discrepancy closed.


## Dependency-scope remediation (2026-11-30)

The old export was re-aggregated by package and exact alert ID. The nine default-runtime integrations removed in PR #40 accounted for **45 unique IDs / 86 occurrences**, all exclusive to those packages (Azure/MSAL, Polars and Pyroscope). Their contribution was 8 `gptAnomaly` and 2 `gptSecurity` IDs, with no `potentialVulnerability` IDs. The PR’s Socket alert check reports no new dependency alerts.

The separate optional audio lock is a different scope: `numpy` + `soundfile` accounted for 147 unique IDs / 937 occurrences in the old full-source export, including 30 of the 47 potential-vulnerability IDs. They remain opt-in and are not installed in the default runtime. Do not describe them as core runtime exposure; do not hide them from full-project scanning either. Their source-build findings are mitigated for the supported wheel-only install but remain visible as upstream package capabilities.

The remaining 17 potential-vulnerability IDs in the old export are all PyYAML’s generic unsafe-constructor patterns. Shadow and LiteLLM use SafeLoader-based APIs, and Shadow’s existing regression test rejects Python object-apply tags. This is an evidence-backed call-path disposition, not a deletion of PyYAML or a claim that the package has no unsafe API.


The post-trim scan `9ee03f2d-2917-439d-a129-820843f7f7a9` is now the current scan and its 911-key CSV is committed at `socket-alert-register-2026-11-30.csv`. Reconciliation against the historical 956-key register found 45 removed alert IDs and zero new IDs after PR #40. All 911 current rows remain OPEN and carry `action: ignore` from organization policy (633 low, 278 middle). The dashboard's zero-active view, the report's `healthy=true` and the default warn report are policy-filtered; none is evidence that the raw findings have been remediated.
