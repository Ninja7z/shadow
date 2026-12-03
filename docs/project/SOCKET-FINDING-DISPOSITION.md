**Snapshot:** current post-trim Socket scan retrieved 2026-11-30; register regenerated from the raw export and reconciled 2026-12-01
**State:** all 911 current stable alert keys are recorded; 369 have source/reachability crosswalks (47 potential-vulnerability, 34 gptSecurity, 288 gptAnomaly), and 57 license rows have exact notice-inventory matches pending legal review; every raw row remains OPEN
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

**Upstream context:** NumPy's [issue #32044](https://github.com/numpy/numpy/issues/32044) documents the `.f2py_f2cmap` `eval()` behavior and was closed as not planned because F2PY assumes a trusted build directory; NumPy's [security guidance](https://numpy.org/doc/stable/reference/security.html) explicitly says F2PY is not safe for untrusted input and must run with the same privileges as the resulting program. This supports treating the finding as a build-tool boundary, not as a normal array-processing path. PyYAML's [loader guidance](https://github.com/yaml/pyyaml/wiki/PyYAML-yaml.load%28input%29-Deprecation) distinguishes `SafeLoader` from the Python-object constructors; Shadow's test verifies an `!!python/object/apply` payload is rejected.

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

### Current 288 GPT-anomaly IDs — individual source and Gateway review (2026-12-01)

The current scan's 288 `gptAnomaly` keys now each have an individual row in [`socket-gpt-anomaly-dispositions-2026-12-01.csv`](socket-gpt-anomaly-dispositions-2026-12-01.csv). This is not a single CFFI finding or a package-level blanket disposition: the crosswalk preserves all 288 stable keys, raw package/version/path/occurrence/policy fields, the full scanner note, confidence, source behavior, Gateway reachability, control and residual risk. It contains **82 distinct exact evidence fingerprints** (package + version + file location + scanner note) across **25 package identities**. All 288 flagged file paths resolve against a versioned source distribution, the exact locked wheel, the verified pywin32 artifact or the npm package tree. PyPI sdist/wheel SHA-256 values, the pywin32 `b312` source commit, and the npm `yaml@2.9.1` lock integrity are recorded per row.

| Package | IDs | Review focus |
|---|---:|---|
| `cffi` | 104 | Two distinct build/code-generation `exec` paths. CFFI is in the core lock, but supported core installation is hash-verified and wheel-only; source-build hooks remain risky when users manually build untrusted extensions. |
| `numpy` | 71 | Optional audio only. Separates `_datasource.py` URL/cache I/O, F2PY/Meson code generation, native-load examples, and individual docs/CI/maintainer tools. Supported audio setup is wheel-only; no Gateway callsite for DataSource was found. |
| `pywin32` | 35 | Five distinct Windows utilities/demos, seven IDs each. They are actually present in the Windows wheel: IIS/ISAPI deployment, privileged ACL/audit demo, service/debug utility, debug-DLL registry helper and Explorer/PIDL pickle demo. No Shadow/LiteLLM callsite uses them; they are not absent from the package. |
| `cryptography` | 19 | RSA parameter/prime-recovery APIs. These are legitimate key-recovery helpers, not malware; no Gateway callsite passes request data to them. |
| `litellm` | 16 | Four telemetry/UI/export groups plus GigaChat image fetch and the access-group fail-open. Shadow now blocks third-party logging callbacks, GigaChat deployments, the bundled admin UI assets and unsupported authorization settings before launch. |
| `huggingface-hub` | 8 | Explicit CLI extension execution, Git LFS transfer IPC, WaveSpeed output/path handling and a **real residual path-traversal issue** in remote skill installation. The latter is outside the Gateway request path and remains unfixed in the pinned upstream CLI. |
| `mcp` | 4 | Client/server examples: command launch with inherited environment, demo OAuth/bearer authentication and website-fetch SSRF. None of the flagged example files is imported or started by the Gateway. |
| `fastapi`, `orjson`, `pygments` | 9 | Documentation/tutorial examples, native unwinding primitives and explicit dynamic lexer loading. No tainted Gateway invocation of the flagged helpers was identified. |
| `anyio`, `botocore`, `fsspec`, `hf-xet`, `jinja2`, `prompt-toolkit`, `pyyaml` | 12 | Process-pool pickle IPC, environment-selected Botocore plugins, FTP, Xet chunk parsing, bytecode-cache pickle, interactive shell toolbar and test-only YAML helpers. The Gateway has no call path for the flagged process/FTP/cache/toolbar/test helpers; Shadow strips the Botocore plugin environment, rejects the same plugin variable in LiteLLM YAML `environment_variables`, disables Xet in the child process, and rejects YAML overrides that would re-enable Xet. |
| `backports-zstd`, `pynacl`, `sniffio`, `soundfile`, `tiktoken`, `typing-inspection`, `uvloop`, `yaml` | 8 | Native thread-pool callback/Argon2 primitives, maintainer or docs/build scripts, platform-specific source and optional YAML reviver callbacks. They are legitimate library/build capabilities; no untrusted Gateway callback path was identified. |

**Scanner-field discrepancy preserved:** every one of the 288 raw Socket rows says `severity=low`, while the nested scanner `props_json.risk` says `medium` for all 288. The crosswalk keeps both fields and does not silently choose one. The nested confidence values range from 0.60 to 0.99. Every key also retains `policy_action=ignore` from `org-policy`; this is suppression, not a repair or a false-positive determination.

**Pinned-source verification:** LiteLLM `1.111.0` reads `LITELLM_UI_PATH` when mounting `/ui` and `/_next`; the Shadow-managed replacement keeps the API process but serves no bundled dashboard JavaScript. See the [pinned LiteLLM mount implementation](https://github.com/BerriAI/litellm/blob/v1.111.0/litellm/proxy/proxy_server.py#L2658-L2784). The pinned Hugging Face Hub `2.4.0` reads `HF_HUB_DISABLE_XET` as a boolean environment switch; see [its constants implementation](https://github.com/huggingface/huggingface_hub/blob/v2.4.0/src/huggingface_hub/constants.py#L301-L303). These checks validate the exact dependency versions in `requirements.lock`, not a floating upstream version.

**Runtime controls added or confirmed in the supported Gateway:** `litellm_settings` callbacks/guardrails/alerting/custom provider hooks are rejected; GigaChat is not accepted; the LiteLLM dashboard's `/ui` and `/_next` assets point to a private empty static tree; `BOTOCORE_EXPERIMENTAL__PLUGINS` is removed from the child environment and rejected in YAML `environment_variables`; `HF_HUB_DISABLE_XET=1` keeps Hugging Face tokenizer downloads on the ordinary HTTP fallback, with YAML attempts to re-enable Xet rejected; existing single-user authorization validation blocks DB-backed group scopes and custom auth. These controls preserve the OpenAI/Anthropic API path, not the optional LiteLLM admin dashboard or third-party integrations.

**Residuals are explicit:** the pinned `huggingface_hub==2.4.0` CLI has a potential local path escape if the marketplace bucket returns a file path containing `..` segments. In `huggingface_hub/cli/_skills.py:245-248`, `_download_skill_files` joins `PurePosixPath(relative).parts` under the install directory without rejecting traversal segments; `huggingface_hub/hf_api.py:15159-15171` converts the supplied destination to an absolute path and schedules the write without checking containment. Exploitation would require a malicious/compromised bucket path and manual invocation of `hf skills add/update`; Shadow does not invoke this helper from its Gateway request path. The pywin32 examples/admin tools remain in the Windows wheel, CFFI source-build hooks remain in upstream source, and manual source builds/third-party CLI use are outside the supported Gateway path. No raw alert was closed or relabeled `false_positive`; all 288 remain `OPEN` in the register.

### Current 57 license-category IDs — notice inventory crosswalk (2026-12-01)

The 57 current license-category keys now each match an exact package/version row in `THIRD_PARTY_NOTICES.md`; the per-key join is recorded in [`socket-license-dispositions-2026-12-01.csv`](socket-license-dispositions-2026-12-01.csv). The rows preserve the raw alert key, package, version, alert type, source location, policy and OPEN status, alongside the notice section, reported license evidence and upstream package reference. The notice inventory validator passes for 107 Python core pins, two optional audio-only additions and seven npm packages, and all 57 Socket license rows have an exact version match.

**Artifact evidence and distribution scope — 2026-12-02:** the retained raw Socket export contains 254 package-artifact records across 23 unique distributions for these 57 keys. Every one of the 23 distributions has at least one exact `license file` path in `licenseDetails`; the per-key crosswalk now records artifact record counts, artifact kinds, license-file evidence counts/samples and whether the npm release bundles Python dependency artifacts. The npm package allowlist ships the Shadow CLI/runtime wrapper and lock files, not Python wheels or native dependency binaries; the release-gate tarball check now rejects `node_modules`, virtual environments, wheels and native `.so`/`.dll`/`.dylib` artifacts. The dependencies are installed separately by the operator from PyPI and retain their own license files. This is a distribution-scope evidence review, **not a legal interpretation or clearance**. A future prebuilt runtime/audio bundle still requires exact target-artifact and LGPL source/replaceability review. All 57 raw Socket rows remain `OPEN`; policy `ignore` is suppression, not remediation or permission to redistribute.

### Remaining 485 behavior/capability IDs — exact dependency-scope mapping (2026-12-01)

Before interpreting these signals as Gateway exposure, all 485 stable keys were joined to the exact locked package version: **466** rows map to current versions in 106 Python core distributions, **13** to two optional-audio-only distributions, and **5** to four npm distributions. One historical `semver==3.1.2` row is separately mapped to the fixed `semver==3.1.3` pin in [`socket-semver-remediation-2026-12-01.csv`](socket-semver-remediation-2026-12-01.csv); its historical URL-string alert remains OPEN and is not reclassified as the later CVE. No row is unmatched or silently discarded. The alert types are 177 `urlStrings`, 87 `filesystemAccess`, 54 `networkAccess`, 51 `shellAccess`, 48 `usesEval`, 32 `hasNativeCode`, 24 `envVars`, 7 `installScripts` and 5 `gptDidYouMean`.

This is dependency-scope mapping only, not source-path or call-reachability disposition. It does not establish that the flagged behavior is safe, malicious, or reachable from user requests. The optional-audio rows need to be assessed separately from the default Gateway install; npm rows need to be assessed against the published package tree; Python-core rows need exact artifact path and callsite review. The 485 raw rows remain `OPEN`, and policy `ignore` remains suppression rather than remediation. Regression test: `tests/test_socket_other_alert_scope.py`.

### Remaining 485 — source-location evidence coverage (2026-12-01)

The package/version join above is not enough to establish what code Socket flagged. The raw register's `file_locations` coverage is incomplete for several behavior categories, so the following counts are the actual next-review queue, not presumed false positives:

| Category | IDs | IDs with a source location | Still missing a source location |
|---|---:|---:|---:|
| `shellAccess` | 51 | 4 | 47 |
| `usesEval` | 48 | 18 | 30 |
| `envVars` | 24 | 11 | 13 |
| `filesystemAccess` | 87 | 17 | 70 |
| `networkAccess` | 54 | 17 | 37 |
| `installScripts` | 7 | 7 | 0 |
| `hasNativeCode` | 32 | 26 | 6 |

These seven execution-relevant categories account for 303 IDs; only 100 currently include a file location in the export. The remaining 203 cannot be source-reviewed from the current CSV alone. In particular, **47 of 51 shell-access alerts lack a path**, so they cannot responsibly be declared benign or fixed by changing Shadow code. The next evidence request must obtain Socket's per-alert source snippets/locations (or reproduce the scanner output against the exact package artifact). The 7 install-script findings all include build-script paths and should be reviewed as build-time behavior separately from runtime execution.

### Raw export confirmation and consolidated pathless ledger — 2026-12-02

The retained raw scan-view JSON (`/home/mint/.cache/shadow-socket-scan-9ee03f2d.json`, not committed) was inspected directly. It contains 2,770 package records and alert objects with `key`, `type`, `severity`, `category`, optional `file`/`start`/`end`, `props` and policy fields; it contains no source-code snippet field. The raw occurrences confirm the same 203 execution-related stable keys without a source path. They are now individually indexed in [`socket-pathless-execution-evidence-2026-12-02.csv`](socket-pathless-execution-evidence-2026-12-02.csv), with raw occurrence counts, artifact kinds, unchanged policy/status and the exact evidence still required.

For `shellAccess`, the raw export has 389 occurrences across 51 stable keys: only 4 occurrences include a file path, while 385 have no file/line data; the other 47 stable keys have no source location at all. The 177 `urlStrings` keys account for 1,325 occurrences and none has a file path. These are source-evidence gaps, not evidence of malicious execution and not grounds for false-positive closure. Regression coverage: `tests/test_socket_pathless_execution_evidence.py`.

All rows remain `OPEN`. A missing source location is an evidence gap, not a clean result.

#### `networkAccess` and `envVars` — exact-key evidence inventory (2026-12-01)

The 54 `networkAccess` and 24 `envVars` IDs now have one row each in [`socket-network-env-dispositions-2026-12-01.csv`](socket-network-env-dispositions-2026-12-01.csv). The export supplies a file path for 17/54 network indicators and 11/24 environment-variable indicators. It supplies no source snippets for either group; the `networkAccess` `props_json` fields are empty. For `envVars`, only two records expose a concrete name: `ACCESSIBLE` in `@clack/core` and `CI` in `@clack/prompts`. The remaining 22 do not provide the exact variable name in the normalized export.

The sidecar preserves every stable key, package/version, manifest, location, occurrence, raw policy/status and available property payload. Its path-context column is explicitly a filename/path hint (tests, tools, docs/config or an unresolved shipped module), not a source-code conclusion. **None of the 78 is marked fixed, benign, or unreachable.** Every raw record remains `OPEN`. For the 37 network and 13 environment-variable records without a path, the next requirement is the original Socket source location/snippet. For the other 28, inspect the exact pinned artifact and trace the flagged callsite into the Gateway before considering any code or outbound-network restriction. Regression coverage asserts all 78 keys, the 17/11 path counts, the two explicit environment names and unchanged OPEN status.

The 17 located `networkAccess` records received a separate preliminary source-context pass in [`socket-network-source-review-2026-12-01.csv`](socket-network-source-review-2026-12-01.csv). The version-tag review distinguishes obvious tests/maintenance tools from runtime/optional modules, but it is **not artifact-level clearance**: five GitHub-tag file/line ranges do not match Socket's reported line offsets (Boto3, FastAPI, FileLock, OpenTelemetry and tiktoken), and several other rows were classified from path names only. Exact wheel/sdist hashes and Socket snippets are still needed before closing any key.

Notable behavior in the tagged upstream source: `filelock` calls `socket.gethostname()` for local lock identity; the flagged cryptography function compares DNS-name constraints; FastAPI uses `http.client.responses` to label status codes; Granian passes the pre-created server socket/IPC handle to worker processes; MCP's Streamable HTTP transport handles inbound ASGI requests; and prompt-toolkit's optional Telnet server can bind/listen if explicitly started. `tiktoken` does perform an HTTP GET when a remote tokenizer asset URL is supplied, then verifies the expected hash and caches the content. This is an asset-fetch path, not evidence that prompt bodies or API keys are sent by that loader. The OpenTelemetry module includes a sample `httpbin.org` request, but its Socket line offset does not match the fetched tagged file. A search of first-party `scripts/`, `src/` and `tests/` found no direct imports/calls of the Telnet server or MCP Streamable HTTP server; it does not prove absence of indirect LiteLLM usage. Every one of the 17 raw alerts stays `OPEN`.

#### `shellAccess` — the four available source locations

The 51 shell-access IDs are high priority, but the export supplies a source path for only four. Those four are: `pycparser==3.12` at `pycparser/__init__.py:382-417`; `python-dateutil==2.9.0.post0` at `dateutil/zoneinfo/rebuild.py:67-114`; `soundfile==0.14.0` at `soundfile-0.14.0/doc/conf.py:473-508`; and `orjson==3.13.0` at `orjson-3.13.0/include/yyjson/yyjson.h:0-0`. The SoundFile path is documentation configuration; the orjson path is a C header, not a Python shell invocation. The exact upstream sources clarify the two Python capabilities: `pycparser.preprocess_file()` invokes the configured C preprocessor, and `parse_file()` only does so when its caller explicitly sets `use_cpp=True`; Shadow has no direct `pycparser` import or call. `dateutil.zoneinfo.rebuild.rebuild()` is a timezone-database maintenance utility that invokes `zic` to rebuild the bundled timezone archive; it is not part of ordinary timezone lookup, and Shadow has no direct call to it. The SoundFile path is Sphinx documentation configuration, while the orjson path is a C header. These are strong non-runtime indicators, but the alerts remain open until Socket reachability and the exact installed artifact are reconciled. The other 47 have no source location in the export. Regression coverage pins the exact four locations while keeping all 51 rows open.

#### `urlStrings` — per-key URL inventory, source context still missing (2026-12-01)

All **177** `urlStrings` alert keys now have an individual record in [`socket-urlstrings-dispositions-2026-12-01.csv`](socket-urlstrings-dispositions-2026-12-01.csv). The raw Socket export contains **8,829 URL values**, **1,566 distinct host strings**, and no `file_locations` value for any of the 177 keys. Schemes are 7,681 `https`, 1,134 `http`, and 14 `ftp`. Frequently occurring host strings include `github.com`, `redis.io`, `huggingface.co`, IETF references, official project documentation, and loopback/example addresses such as `127.0.0.1` and `0.0.0.0`.

These are strings found in package artifacts, **not observed outbound requests**. A URL may be a documentation link, test fixture, sample endpoint, or a runtime target; without the source path and callsite, this export cannot distinguish them. The sidecar records per-key scheme counts, unique-host counts, top hosts, private/loopback IP counts and a SHA-256 fingerprint of the unique URL-value set, while explicitly assigning no runtime-network conclusion. All 177 raw alerts remain `OPEN` with the original policy action. The next evidence step is to obtain Socket's per-alert snippets/source locations or reproduce the scanner against the exact pinned artifact, then trace only the exact flagged callsites. Regression coverage: `test_urlstrings_crosswalk_maps_every_key_without_inferring_network_execution` in `tests/test_socket_other_alert_scope.py`.

#### `gptDidYouMean` — package-name similarity and dependency provenance (2026-12-01)

The five `gptDidYouMean` keys now have individual rows in [`socket-gpt-did-you-mean-dispositions-2026-12-01.csv`](socket-gpt-did-you-mean-dispositions-2026-12-01.csv). The scanner's `alternatePackage` field proposes a similar name; it does not by itself prove typosquatting, malicious code or a compromised publisher. The exact lock ancestry is now preserved:

| Package | IDs | Locked relationship | Review result |
|---|---:|---|---|
| `fast-string-width@3.0.2` | 1 | Declared by `@clack/core@1.6.0` and `@clack/prompts@1.9.0`; SRI integrity in `package-lock.json` | Real terminal string-width dependency; npm metadata identifies Fabio Spampinato and MIT. Exact tarball bytes/source still need artifact review. |
| `fast-wrap-ansi@0.2.2` | 1 | Declared by both Clack prompt packages; itself depends on `fast-string-width`; SRI integrity in lock | Real ANSI-aware terminal wrapping dependency according to npm metadata; exact maintainer/source provenance not independently confirmed in this pass. |
| `httpcore2@2.16.2` | 2 | Transitive dependency of explicitly declared `httpx2@2.16.2` | Pydantic-maintained HTTPX2 companion; the PyPI artifacts have trusted-publishing provenance. Two distinct Socket keys represent the same package/version and remain separate. |
| `httpx2-jsfetch@1.0` | 1 | Conditional dependency from `httpx2`, guarded by `sys_platform == 'emscripten'` | Pyodide/Emscripten-only JavaScript Fetch transport; not installed on supported Linux/macOS/Windows targets. PyPI 1.0 artifacts show no provenance attestation, so this remains an evidence gap. |

`httpx2` is not an accidental spelling substitution in this repository: `requirements.txt` explicitly declares it, and the `httpx2`/`httpcore2` package names are the Pydantic-maintained continuation of HTTPX/HTTPCore. The lock maps `httpcore2` to `httpx2`; the Emscripten-only transport has a platform marker. The `fast-*` packages are direct, lock-resolved dependencies of the supported CLI prompt stack, not hidden additions to the Python inference path. These relationships explain why the names are present; they do **not** clear supply-chain risk. All five raw Socket keys remain `OPEN`.

**New upstream release consciously not auto-adopted:** `httpx2` and `httpcore2` `2.17.0` were published on 2026-11-30 with full PyPI provenance. `httpcore2` fixes propagation of retry/local-address/Unix-domain-socket/socket options through HTTP proxy connections and async streamed-response shutdown; `httpx2` improves URL handling and adds a cache for the 128 most recent URL strings (up to 2,048 characters), including embedded credentials, retained in memory until eviction. The current `2.16.2` lock was kept pending review of that credential-retention behavior against Shadow's provider/proxy URL handling. This is a deliberate dependency-review hold, not a claim that 2.17.0 is vulnerable. Reassess before the next dependency refresh. Regression coverage checks all five exact keys, Clack dependency ancestry, PyPI lock versions, Emscripten marker and unchanged OPEN status.

#### `installScripts` preliminary classification

All 7 `installScripts` records point to Rust `build.rs` files, not to a project-owned Shadow startup script: `cryptography==50.0.2`, `granian==2.8.9`, `jiter==0.19.0`, `litellm==1.111.0`, `orjson==3.13.0`, `pydantic-core==2.50.5`, and `rpds-py==2026.9.1`. These are build-time hooks for native-extension/toolchain setup. The current source checkout does not contain the extracted package source trees, and the Socket CSV has no source snippets (`props_variants_json` is empty), so the actual commands in those hooks have not yet been reviewed. This makes the alert class understandable but **not yet cleared**.

The supported installation boundary is independently verifiable: `scripts/shadow.py` installs the core lock through both the `uv` and `pip` paths with `--require-hashes --only-binary=:all:`. The release workflow and Linux/Windows/macOS CI also resolve the same core lock with that wheel-only constraint. This is why the supported installer does not execute any of these Rust `build.rs` hooks. A wheel installation does not execute package `build.rs` hooks. The exact seven-key crosswalk is [`socket-install-script-dispositions-2026-12-01.csv`](socket-install-script-dispositions-2026-12-01.csv): each row is `mitigated_for_supported_wheel_only_install; source_build_hooks_remain`, while its raw alert status remains `OPEN`. This is a supported-path mitigation, **not** proof that the upstream build scripts are safe. Manual source builds or installs that bypass Shadow's managed setup remain outside the supported boundary; obtain the exact sdist/build snippets before making any claim about their behavior.
 Regression coverage: `tests/test_socket_other_alert_scope.py` asserts these counts and verifies that scope mapping does not change raw review status.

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

## Source-location triage: `usesEval` and `filesystemAccess` (2026-12-01)

The current 911-key register contains 48 `usesEval` IDs and 87 `filesystemAccess` IDs. Socket supplies a source location for only 18 and 17 respectively. This is a coverage limitation: absence of a location is not evidence that a package is clean, and a path in a package archive is not evidence that Shadow executes it.

The 18 `usesEval` source hits span: botocore, FastAPI, frozenlist, Gunicorn, h11, HTTPX, huggingface-hub, markdown-it-py, packaging, propcache, Pydantic, regex, Rich, six, tiktoken, tqdm, websockets and yarl. Several locations are explicitly tests, examples, setup/build tooling, documentation or educational CLI code (including FastAPI/HTTPX tests, Gunicorn examples, h11/websockets setup, packaging docs and tiktoken's educational module). The remaining locations are in shipped Python modules and need call-path review; do not infer safety from the package name or from the fact that a scanner labels the behavior `eval`.

The 17 `filesystemAccess` source hits span: @clack/prompts, aiosignal, attrs, FastAPI, importlib-metadata, jmespath, jsonschema-specifications, mcp-types, oauthlib, PyYAML, referencing, rpds-py, six, typing-extensions, tzdata, uvloop and zipp. The reported paths include tests, docs, nox/setup/build helpers and shipped modules. The higher-priority runtime-looking paths include @clack/prompts' distributed JS bundle, FastAPI's background module, mcp-types' type module, PyYAML's serializer, typing-extensions, uvloop's test base and zipp; the raw scan JSON contains a `props` object only for `@clack/prompts` (`{"module":"node:fs"}`); the other 17 located filesystem records have `props: null`, and all located `usesEval` records have no `props` field. The export therefore gives us paths and line ranges, not the actual matched source snippets or behavior. These remain leads rather than confirmed data exfiltration or arbitrary file access.

Shadow's own file operations are concentrated in `scripts/shadow.py` and use explicit paths, `O_NOFOLLOW`, directory-relative opens and bounded config reads/writes. That code is not evidence that third-party package alerts are harmless; it defines the first-party call path to compare against the exact dependency source. A local grep of the checkout found no direct imports/calls for FastAPI, mcp-types, huggingface-hub, tiktoken or tqdm; these are not installed in the host Python environment, so this grep is not a substitute for inspecting the managed lock artifacts.

**Disposition:** no `usesEval` or `filesystemAccess` ID was closed, suppressed, or reclassified as false positive. Next evidence required: retrieve the exact Socket alert `props`/source snippets (not just file paths), inspect the exact locked wheel/sdist contents for the shipped-module hits, and trace whether Shadow's supported CLI/runtime imports or invokes them. The regression test pins the complete 18/17 source-hit package inventory and requires all rows to remain `OPEN`.

## Source-location triage: network, environment and URL indicators (2026-12-01)

The current register has 54 `networkAccess` IDs (17 with source locations), 24 `envVars` IDs (11 with locations), and 177 `urlStrings` IDs (none with a source location). These are capability indicators, not proof that prompts, credentials or private files leave the machine. Conversely, the 37 missing network/environment locations and all 177 unlocated URL indicators remain evidence gaps, not clean results.

The located `networkAccess` paths include explicit tests and maintenance tooling (`backports-zstd` tests, MarkdownIt tests, multidict/orjson/wcwidth table-generation tools, Pydantic path tests, idna data tooling and tzlocal mapping updater). Other paths are shipped modules: boto3 compatibility handling, cryptography X.509 verification types, FastAPI OpenAPI utilities, filelock host identity, Granian multiprocessing, MCP streamable HTTP, OpenTelemetry propagation, prompt-toolkit's optional telnet server and tiktoken's remote BPE loader. These need a reachability/configuration review. In particular, MCP streamable HTTP and tiktoken remote loading are legitimate network features with distinct trust boundaries; their presence in dependencies does not establish that Shadow enables them for a request.

The located `envVars` paths include Clack terminal accessibility/CI detection, aiohttp's vendored llhttp lint configuration, dnspython Windows utilities, FastAPI's client-generation tutorial, FileLock development tasks, Granian native runtime, Requests utility handling, rpds-py build script, tzlocal Windows timezone support and urllib3's Emscripten worker. The two Clack findings identify `ACCESSIBLE` and `CI`, not credential variable names. Granian and Requests are shipped modules and remain higher-priority for exact source review.

`urlStrings` has 177 IDs but no file locations or matched URL values in the normalized export. No URL allowlist or blanket network block is justified from this data: the Gateway must contact configured inference providers, and local Ollama traffic must remain loopback-only. Obtain the raw per-alert source evidence from Socket before changing outbound networking.

**Disposition:** all 255 IDs across these three types remain `OPEN`. The new regression test pins the complete 17/11 source-hit package inventories, the 177 URL indicator count and the open status. No alert was closed or suppressed.

## `urlStrings` literal-host crosswalk (2026-12-01)

The retained raw Socket scan cache (`shadow-socket-scan-9ee03f2d.json`, SHA-256 recorded in the crosswalk) exposes `props.urls` for every one of the **177** stable `urlStrings` alert keys. Across the raw scan there are **1,325 package-level alert instances** and **25,397 URL literal values**, which normalize to **1,557 distinct hostnames** after removing trailing-dot variants. All 177 keys match the normalized register exactly. The privacy-preserving [`socket-urlstrings-hosts-2026-12-01.csv`](socket-urlstrings-hosts-2026-12-01.csv) records per-key package/version, occurrence and URL counts, top hostnames, loopback/private/link-local/example host indicators, source-cache SHA-256 and an explicit OPEN disposition. It intentionally stores hostnames only, not URL paths, queries or credentials.

The largest host counts are `github.com` (4,432), `datatracker.ietf.org` (1,559), `redis.io` (1,056), `en.wikipedia.org` (762), `docs.python.org` (719), `docs.aiohttp.org` (647), `docs.litellm.ai` (504), `python.org` (458), `bugs.python.org` (435), `numpy.org` (404), `platform.openai.com` (394), and `openaipublic.blob.core.windows.net` (384). These are **source literals**, not observed DNS queries, HTTP requests or egress events. The alert type alone cannot prove that any host was contacted.

The raw strings also include obvious test/fixture destinations (`attacker.invalid`, `reader.invalid`, `fixture.invalid`, `outside.invalid`, `example.com`, `bad.origin`), loopback and wildcard addresses (`127.0.0.1`, `0.0.0.0`), private test addresses, and link-local metadata addresses. Those fixture values are not evidence of outbound traffic. The important conditional cases are:

- `botocore==1.44.11` contains the standard EC2/ECS metadata endpoints: the exact installed source places `169.254.169.254` in `botocore/utils.py`'s instance-metadata base URL and `169.254.170.2` / `169.254.170.23` in the ECS credential endpoint logic. These are credential-provider behaviors when the AWS credential chain is invoked, not evidence that the Gateway contacted metadata. AWS/Bedrock support must be reviewed with explicit credentials and metadata access disabled or constrained where the host environment is not trusted.
- `tiktoken==0.14.0` embeds the official OpenAI public BPE asset URLs. LiteLLM's token-count fallback can select tiktoken for models without a bundled tokenizer; tiktoken's loader checks the downloaded asset against a pinned SHA-256 before use. In LiteLLM 1.111.0, budget reservation first checks for budget counters; only when counters exist does it calculate input tokens. A local/custom model name may therefore trigger lazy retrieval of a tokenizer asset if that code path is used and the cache is empty. This should be verified against the deployed budget configuration and cache state, not described as a scan-time connection.
- `api.pwnedpasswords.com` is used by LiteLLM's HIBP k-anonymity check only in DB-backed user password create/update flows. It sends the first five hexadecimal characters of the password's SHA-1 hash, with padding, and never sends the plaintext password. Shadow has no DB-backed password lifecycle, so the generated config now sets `general_settings.password_policy_check_breached_passwords=false`; the runtime validator normalizes legacy configs to false and rejects attempts to turn it back on. This removes that optional egress path from the supported single-master-key deployment.
- The suspicious-looking `https://attacker.com/api.groq.com/openai/v1` string is in LiteLLM's `_endpoint_matches_api_base` security documentation describing a URL-confusion attack that could forward `GROQ_API_KEY` to an attacker-controlled host. It is an illustrative attack string attached to the parser's exact-host validation, not a destination used by the Gateway. `webhook-test.com` appears in a generic-callback configuration example; Shadow's existing guard rejects `callbacks`, `success_callback`, `failure_callback` and external alerting before startup. `0.0.0.0:9999` is an A2A agent URL example.
- `litellm==1.111.0` contains many provider API and documentation URLs. Their presence is expected for a multi-provider proxy; whether a specific provider endpoint can be used is governed by the configured provider and route, not the existence of a string in its source.

**Disposition:** all 177 `urlStrings` keys remain `OPEN`. This crosswalk turns opaque URL counts into reviewable hostname evidence, but does not close findings or change outbound policy. Next actions are to verify AWS credential-chain use/metadata reachability in the Gateway's supported Bedrock configuration, verify whether budget-reservation counters are configured for local Ollama deployments and whether tiktoken cache is prepopulated, and obtain source paths/snippets for the remaining URL keys if Socket can supply them. Regression coverage: `tests/test_socket_urlstrings_crosswalk.py`.

## Exact source index for the five behavior categories (2026-12-01)

The raw scan cache supports a source index for every path-bearing ID in `shellAccess`, `usesEval`, `filesystemAccess`, `networkAccess` and `envVars`: **67 unique IDs** (4, 18, 17, 17 and 11 respectively), representing 536 repeated package-level alert records. The index [`socket-behavior-source-index-2026-12-01.csv`](socket-behavior-source-index-2026-12-01.csv) joins each key to the canonical package/version from the register, raw scanner path and offsets, occurrence count, policy source, and a SHA-256 for any matching file in the active managed venv. The raw Socket export normalizes the npm names `@clack/core` and `@clack/prompts` to `core` and `prompts`; the index preserves both names but uses the canonical scoped names from the register.

At the 2026-12-01 Mint runtime snapshot, **44 source files across 29 alert IDs** were found in the managed venv at the exact locked package version and hashed. **38 source paths** were not present in that runtime installation; those paths are predominantly tests, examples, docs, setup/nox scripts, build tools or non-wheel C headers. This is meaningful reachability evidence for the shipped runtime boundary, not a resolution of the underlying Socket alerts. All 67 remain `OPEN`; all are `ignore` decisions originating from `org-policy`, so the status reflects suppression, not remediation.

The source checks also clarify several matches that a category label alone makes sound worse than they are:

- `pydantic/v1/utils.py` uses `eval('__IPYTHON__')` to detect an IPython environment. The expression is a constant; it is not built from a prompt, request body or user-supplied expression.
- `six.py` and Botocore's vendored six use `exec_` to provide Python-version compatibility helpers, including fixed source strings for exception helpers. `tqdm/contrib/concurrent.py` returns an `exec` initializer for its own multiprocessing lock helper. These are dynamic execution capabilities, but the reviewed code does not evaluate request data. Other `usesEval` paths are terminal input handlers, CLI parsers, test files, documentation, build helpers, examples, or the regex package's eval-able representation/comment.
- FastAPI's `background.py` contains `open("log.txt")` inside a documentation example in its module docstring; it is not executed at import. PyYAML's `Serializer.open()` operates on the serializer's stream object, `typing_extensions.py` contains `open('/some/file')` in a protocol docstring example, and `zipp`'s `open()` reads an entry inside an existing ZIP archive. These are not arbitrary path opens by the Gateway.
- `filelock/_identity/_host.py` reads the host name via `socket`; Granian uses sockets for worker IPC; `boto3/compat.py` references `socket.error` for compatibility. They do not, by themselves, establish outbound network calls. The MCP streamable-HTTP implementation and prompt-toolkit Telnet server are real optional server features, but are separate from the Gateway's default route unless explicitly configured.
- `tiktoken/load.py` is a real HTTP fetch path for public BPE assets. LiteLLM's Python token-count fallback may use it for an unknown/custom model when a budget counter is configured and the asset cache is empty. In `tiktoken==0.14.0`, the default OpenAI BPE URLs are fixed to `openaipublic.blob.core.windows.net` and each expected SHA-256 is hard-coded in `tiktoken_ext/openai_public.py`; the loader fetches static tokenizer bytes and does not serialize prompt bodies or API keys. This is conditional, integrity-checked asset egress, not evidence that the scan itself or every inference contacted the host.

These are source-level classifications only. No finding was removed, suppressed differently, or marked false positive. The new regression test verifies exact key coverage, raw-occurrence totals, package-name normalization, policy origin and preserved OPEN status.

### `shellAccess` pathless-ID inventory (2026-12-01)

The 47 `shellAccess` IDs whose normalized register has no source location are now listed individually in [`socket-shellaccess-pathless-2026-12-01.csv`](socket-shellaccess-pathless-2026-12-01.csv). Exact package/version joins show that **46** are in the Python core lock and **one** (`numpy==2.5.5`) is in the optional audio lock only; it is not part of the default Gateway runtime. The retained raw Socket export contains **383 repeated package-level occurrences** for these 47 exact IDs and no source-bearing occurrence for the same package/version/key. All 47 still carry `action=ignore` from `actionSource=org-policy` and remain `OPEN`.

The largest repeat counts are `cffi` 100, `websockets` 69, `numpy` 66, `uvloop` 61 and `pywin32` 21. These are occurrences associated with stable alert IDs, not independent vulnerabilities. The counts do not identify which source operation triggered `shellAccess`; the raw export contains no `file`, `props` or code snippet for these IDs. The next required input is a Socket source-detail export/API response with per-key paths/snippets. No shell capability has been cleared or removed solely from this inventory. Regression test: `tests/test_socket_shellaccess_pathless.py`.

## `gptSecurity` source index and triage boundary (2026-12-01)

The 34 `gptSecurity` keys correspond to 42 repeated package-level records. The raw export supplies source paths for all 34, but provides **no explanatory `note` and no `risk` value** for any of them; a generated category and a confidence score are not a vulnerability description. The privacy-safe [`socket-gptsecurity-source-index-2026-12-01.csv`](socket-gptsecurity-source-index-2026-12-01.csv) maps all 34 exact keys to canonical package/version, source path/offset, repeated occurrence count and SHA-256 for files present in the managed venv. Nine keys have a matching installed source file at the locked version; 25 point to paths not present in that runtime installation.

Nine IDs have a source file present in the managed venv at the exact locked version; the index records the package and file hash for each. The other 25 source paths are absent from that runtime installation. One installed hit is LiteLLM's example `custom_auth.py`; Shadow's validator rejects `general_settings.custom_auth`, so this example cannot be selected through a Shadow config. The remaining installed hits include framework, scheduler, parser and formatter modules; their presence in a wheel is not proof that Shadow calls the flagged code. `python-multipart` is a transitive FastAPI parser dependency, so its actual multipart routes and request-size limits remain a specific review item. The other source paths are in examples, tests, docs, build files, optional NumPy audio tooling or non-wheel native sources.

**Disposition:** all 34 keys remain `OPEN`. The policy action is `ignore` from `org-policy`; this is suppression, not remediation. No `gptSecurity` row is closed solely because its source path is an example, a type declaration or absent from the installed venv. The next step is to map the installed `python-multipart` and APScheduler code to actual routes/jobs enabled by Shadow, and obtain Socket's missing note/source evidence before assigning a risk level. Regression test: `tests/test_socket_gptsecurity_source_index.py`.


### Reconciliation with the prior per-key review — 2026-12-01

The latest Socket raw export has no `note` or `risk` field for these 34 IDs, but this must **not** be read as absence of review evidence. The 34 current keys match the 34 rows in `socket-gpt-security-dispositions-2026-11-30.csv` exactly, including package and version. The current [`socket-gptsecurity-source-index-2026-12-01.csv`](socket-gptsecurity-source-index-2026-12-01.csv) now carries the earlier per-key source-risk note, gateway reachability, supported-path control, disposition, verification evidence and review timestamp alongside the latest occurrence counts and installed-file hashes. All 34 prior rows are `source_reviewed`; the current Socket alert status still remains `OPEN` because the scanner action is `ignore` from organization policy.

Additional runtime reconciliation:

- APScheduler's flagged `import_jobs()` pickle-import API has no call site in LiteLLM 1.111.0 or Shadow. The active scheduler is initialized with `MemoryJobStore` and registers internal housekeeping jobs; no persistent SQL/Mongo/Redis jobstore or job-export import is configured.
- The MCP resource helper module flagged by Socket is not imported by LiteLLM 1.111.0, and there are no LiteLLM call sites constructing `FileResource`, `DirectoryResource` or `FunctionResource`. The `mcp` dependency remains an import-time dependency for other protocol/catalog types. Separate router/config review did find lazy MCP management routes and a startup hook that accepts top-level `mcp_servers`; Shadow now rejects non-empty `mcp_servers`/`mcp_tools`/agent configuration and denies the `/v1/mcp`, `/mcp`, `/mcp-rest` and MCP OAuth route families. This is a compensating control for the Gateway; the separate `shadow-mcp-hub` process and its own private configuration are unchanged. No MCP server is registered by the supported Gateway configuration.
- LiteLLM's custom-code guardrail endpoints contain a `compile`/`exec` execution path. Shadow now rejects non-empty top-level `guardrails` (the actual LiteLLM config location, in addition to the older `litellm_settings.guardrails` key) and denies `/guardrails`, `/v2/guardrails` and `/apply_guardrail` before LiteLLM can authenticate or execute submitted source. This closes the configuration/route path in the supported single-user deployment; it does not close the Socket IDs.
- Pygments formatter loading is present in the installed Pygments package, but no import or formatter-loader call was found in the pinned LiteLLM proxy source. No supported Shadow request chooses an arbitrary Pygments formatter.
- The `python-multipart` request path now has a separate runtime guard: the Shadow ASGI wrapper rejects multipart before FastAPI/Starlette parses it and denies file/batch resource routes before storage or parser handlers. This mitigates the supported gateway request path; it does not remove the upstream module or close the Socket ID.

The expanded join and runtime notes are evidence improvements, not alert suppression. No GPT security key was closed.

## `gptAnomaly` source index (2026-12-01)

The current post-trim scan `9ee03f2d-2917-439d-a129-820843f7f7a9` contains **288** `gptAnomaly` stable keys, indexed in [`socket-gptanomaly-source-index-2026-12-01.csv`](socket-gptanomaly-source-index-2026-12-01.csv). Together with **34** current `gptSecurity` keys, this is **322** unique IDs across the two AI-analysis categories. The index keeps canonical package/version, repeated raw occurrence count, source paths/offsets, the set of props fields, bounded explanatory-note summaries and policy/action-source metadata. It deliberately does not turn an AI-generated anomaly label or confidence value into a CVE, severity or proof of exploitability.

The earlier pre-trim scan `3a1157d0-8cb3-44c9-8c5b-4bc07b62fe3b` contained 296 `gptAnomaly` and 36 `gptSecurity` IDs (332 combined). The stable-key delta after PR #40 removed eight anomaly IDs and two security IDs; those ten keys remain preserved in the historical 956-key register but are not part of the active post-trim scan. Exact key comparison shows that the 288-row anomaly sidecar and 34-row security sidecar match the current 911-key register with no missing or extra keys. Do not carry the historical 332 count into current-scan summaries.

All 288 current keys remain `OPEN`; action origin is organization policy, not remediation. These findings must be read alongside the concrete source indexes and runtime reachability notes above, not counted as 288 independent vulnerabilities. Regression test: `tests/test_socket_gptanomaly_source_index.py`.
