# Shadow Gateway dependency security and license triage

**Audit date:** 2026-11-29 (BRT)

**Audited source baseline:** `dc82d79f837a399b56d82cef7be0a227ed081ade` (`shadow-gateway@0.2.0`)

**Scope:** npm production tree, Python core lock, optional audio lock, and the existing third-party notice inventory.

**Purpose:** record reproducible scanner evidence and distinguish confirmed vulnerabilities from heuristic behavior flags. This is an engineering triage, not a legal opinion or a guarantee that no unknown vulnerability exists.

## Executive result

| Surface | Exact scope | Result |
| --- | --- | --- |
| npm advisory audit | Production dependency graph (`npm audit --omit=dev`) | **0 vulnerabilities** |
| Python advisory audit | `requirements.lock` + `requirements-audio.lock`, combined/deduplicated by pip-audit | **0 known vulnerabilities across 113 resolved distributions** |
| npm source behavior review | All seven locked packages in `node_modules` | No `eval`, `new Function`, child-process/shell execution, network clients, filesystem writes, or native binaries found in shipped JS runtime sources |
| npm install behavior | All seven lockfile package records | No package declares an install script (`hasInstallScript` false) |
| Python licensing | Existing `THIRD_PARTY_NOTICES.md` snapshot for 116 core + 5 optional-audio lock records | MIT applies to Shadow-owned code only; third-party terms remain separate. Optional audio includes LGPL components; core includes MPL-covered packages |
| Socket heuristic alerts | Aggregate screenshot counts; independent source/AST inventory of 112 Linux-resolved core distributions | Behavior categories are partially mapped to expected SDK features; Socket AI-anomaly and vulnerability alerts still need package-level export for final disposition |

## Reproduction details

### npm

- Node: `v26.13.1`; npm: `11.20.0`.
- Direct production dependencies: `@clack/prompts@1.9.0` and `yaml@2.9.1`.
- Full locked tree: seven packages, including five transitive packages.
- `npm audit --omit=dev`: `found 0 vulnerabilities`.
- `npm pack --dry-run`: `shadow-gateway-0.2.0.tgz`, 44 files; package size 203.8 kB, unpacked size 575.5 kB.
- `package-lock.json` SHA-256: `d166a257376d0b7220391b0791ba132bfcc2d3129ef63d4ea737f7748531270e`.

The Socket typo-similarity warning is plausibly explained by the legitimate `@clack/prompts` dependency chain:

`@clack/prompts@1.9.0` → `@clack/core@1.6.0` → `fast-string-width@3.0.2` → `fast-string-truncated-width@3.0.3`, plus `fast-wrap-ansi@0.2.2` and `sisteransi@2.0.0`.

For the three unusual-looking package names, the installed package manifests and live npm registry metadata agree on package name, version, MIT license, GitHub repository, maintainer and exact tarball integrity:

- `fast-string-truncated-width@3.0.3` → `fabiospampinato/fast-string-truncated-width`.
- `fast-string-width@3.0.2` → `fabiospampinato/fast-string-width`.
- `fast-wrap-ansi@0.2.2` → `43081j/fast-wrap-ansi`.

The registry integrity values exactly match `package-lock.json`. These packages implement terminal string-width/truncation/ANSI wrapping helpers used by Clack; their names resemble the more common `string-width` and `wrap-ansi`, but the evidence reviewed does not indicate a typo-squatted package. Treat the AI typo flag as a **false positive for this exact locked tree**, subject to rechecking when versions or provenance change.

Static inspection of the seven shipped JavaScript packages found:

- No `eval()` or `new Function`.
- No `child_process`, shell execution, spawn/exec helpers, or native binaries.
- No HTTP clients, `fetch`, XHR, raw network sockets, or runtime network requests.
- No runtime filesystem read/write APIs in the inspected package sources.
- No package install scripts.
- Expected environment reads only: Clack checks terminal/CI accessibility flags; `yaml` contains optional debug logging controlled by `LOG_STREAM`/`LOG_TOKENS`. These are not credential collection by themselves.
- External URL strings found in the YAML package are documentation/specification comments, not network destinations used by its parser.

### Python

- Scanner: `pip-audit 2.10.1`.
- Command: `uvx --from pip-audit pip-audit -r requirements.lock -r requirements-audio.lock --progress-spinner off --format json`.
- Result: `No known vulnerabilities found`; 113 resolved distributions; 0 vulnerability records.
- Core lock: 116 pinned package/version records; optional audio lock: 5 records (three overlap the core set).
- `requirements.lock` SHA-256: `a9aee82a8d893831d1a530be290de69b7f7ea9f023b8cf832d2ed2d8807fbb88`.
- `requirements-audio.lock` SHA-256: `4d4866519b5e2c93b8890d1a763da911cba67d508f55296c212f031db96886a9`.

The count of 113 is the resolver's deduplicated/platform-applicable audit set, not a claim that only 113 entries exist in the two lockfiles. The audit used advisory data available on the audit date; rerun it before each release candidate.

## Python behavior-flag triage (independent source inventory)

To make progress without guessing which packages Socket flagged, the exact hash-locked `requirements.lock` was installed into an isolated Python 3.12 environment with LiteLLM/LiteLLM Proxy 1.111.0. A read-only inventory examined the 112 platform-applicable distributions on Linux, their Python AST call sites, and their native extension files. This is an independent triage, **not a reproduction of Socket's proprietary scanner**; its counts must not be equated with the aggregate Socket counts.

| Behavior family | Linux core-lock inventory | Interpretation |
| --- | ---: | --- |
| Native extension files | 34 files across 29 distributions | Compiled wheels such as `cryptography`, `pydantic-core`, `orjson`, `polars-runtime-32`, `tokenizers`, `hf-xet`, `uvloop`, `aiohttp`, `cffi`, `tiktoken` and `PyYAML`. Their exact wheels are hash-locked; native code is expected for these libraries and is not, by itself, evidence of malicious behavior. |
| Built-in `eval`/`exec`/`compile` AST calls | Found in 14 distributions | Mostly template/code generation, typing/annotation evaluation, compatibility shims and optional plugin/guardrail features; representative paths below. |
| Process/shell API call sites | Found in 23 distributions | Primarily optional CLIs, credential helpers, build helpers, test code, graph viewers and LiteLLM integrations. The existence of a subprocess call does not establish that it is reachable in the Gateway's normal request path. |
| Network API references | 55 distributions | Expected for provider SDKs, HTTP clients, proxy, DNS, telemetry and cloud SDKs. |
| Environment-variable references | 52 distributions | Expected for provider credentials, runtime configuration, cloud authentication and feature toggles. No values were printed or collected by this review. |
| Filesystem API references | 69 distributions | Expected for config, caches, logs, certificates, downloads and local runtime management. |
| URL strings | 97 distributions | Primarily API endpoints, documentation, schemas and source references; URL presence alone does not prove a runtime connection. |
| `.pth`, `setup.py`, `sitecustomize.py` in installed wheel inventory | 0 found | No such startup/install hook file was found in this Linux installed-wheel inventory. This does not replace reviewing platform-specific wheels or future lock changes. |

### Representative dynamic-code findings

- **LiteLLM custom-code guardrail:** source contains `exec()` in `litellm/proxy/guardrails/guardrail_endpoints.py` and `custom_code_guardrail.py`. The feature uses a RestrictedPython sandbox and is admin-gated, but `RestrictedPython` is explicitly excluded from the Shadow lock and is not installed in the exact 1.111.0 environment. The `/guardrails/test_custom_code` route was not registered in the imported proxy app. This code path is not available in the current locked Gateway runtime.
- **Polars:** one `eval()` evaluates a PyArrow predicate in the optional Delta/PyArrow dataset path. `pyarrow` is not installed in the core lock. Polars also supports an explicitly configured `POLARS_DOT_SVG_VIEWER` command when a user asks it to render a graph; this is an opt-in data-visualization path, not a Gateway request handler.
- **Jinja2, attrs, cffi, typing-inspection and typing-extensions:** compile or execute generated template, class, FFI or annotation code. These are normal library internals; CFFI's script execution is a build/code-generation interface, not an install hook discovered in the wheel inventory.
- **Pygments:** can execute locally supplied custom lexer/formatter source when a user explicitly loads such plugins. No custom Pygments plugin is configured by Shadow.
- **Pydantic:** the flagged `eval('__IPYTHON__')` is an environment check, not arbitrary model output execution. `six`/botocore retain a compatibility `exec` shim.

### Representative process/shell findings

- **MCP CLI:** its `shell=True` call is used on Windows to query the version of a fixed `npx.cmd`/`npx.exe`/`npx` allowlist; it is not a caller-supplied arbitrary shell command.
- **Hugging Face Hub CLI:** subprocess calls install and run explicitly selected CLI extensions. This is a user-invoked CLI extension workflow, not automatic Gateway startup behavior.
- **Azure Identity / MSAL / botocore:** subprocess/browser calls support optional Azure/AWS credential-provider flows when configured by the operator.
- **LiteLLM:** subprocess calls cover optional Sentry/Slack/Supabase integrations, sandbox/harness helpers and optional database/Prisma operations. The shipped Shadow runtime example config has no callbacks configured; no optional integration was enabled during this audit.
- **Polars:** its graph viewer can run the operator-supplied `POLARS_DOT_SVG_VIEWER` command only when that opt-in graph-viewing feature is invoked.
- **fsspec/jsonschema/croniter:** several matches are in their installed test or benchmark source files, not production request paths. `websockets`' `os.system("")` is a Windows VT100 initialization no-op.

### MCP and Gateway scope boundary

The `mcp==2.3.0` distribution is present because the pinned LiteLLM `proxy` extra declares it as a dependency. Consequently, the upstream LiteLLM app contains `/mcp`, `/mcp/proxy`, `/toolset/{toolset_name}/mcp` and `/{mcp_server_name}/mcp` transport routes. This is an upstream LiteLLM capability, not a Shadow HUB or a Shadow-added tool integration. In the exact 1.111.0 environment, the global MCP tool registry contained **zero registered tools**; the public Shadow runtime example config contains no MCP server/toolset definitions, and no skills or agents are configured by the Gateway. The current project continues to ship no MCP tool catalog, skills, or agent orchestration as part of the Gateway. If a future configuration change adds MCP servers or tools, it requires a separate explicit scope and security review.

### Socket evidence recovered after this audit snapshot

The original screenshot aggregates (8 potential-vulnerability / 35 AI-anomaly / 10 Python packages) remain historical observations from this audit baseline; the screenshot metadata retained at the time did not include a Socket scan ID, query configuration or timestamp. They cannot be numerically compared with the later identified raw scan without that missing metadata.

The later raw scan `3a1157d0-8cb3-44c9-8c5b-4bc07b62fe3b` (commit `508fbca`, 2026-11-29) is now recorded in [`SOCKET-FINDING-DISPOSITION.md`](SOCKET-FINDING-DISPOSITION.md), with a 956-row unique-key register. Its 2,797 package records contain 125 unique package identities, 8,213 alert occurrences, 956 stable alert keys and 122 alert-bearing package versions. The same scan's `fold=version` policy report returns the 122 package/version rows, `healthy=true`, all `ignore`, and `includeLicensePolicy=false`; this is a policy-folded view, not a clean-scan verdict. Every raw key remains open until individually dispositioned. The raw JSON and API token remain outside Git.

Do not label the remaining AI/behavior/license findings false positives based only on the aggregate screenshot, the independent AST/wheel inventory or the folded policy report. See the current Socket disposition for the exact unit mapping, package map and remaining gates.

## License findings and commercial boundary

The existing `THIRD_PARTY_NOTICES.md` inventory (snapshot 2026-11-28) records package license metadata and component notes for the exact locks. The review found no GPL, AGPL, SSPL, BUSL, or non-commercial-only license identifier in that inventory. It does identify obligations that must remain visible:

- Core runtime includes MPL-2.0 packages (`certifi`, `orjson` under a multi-license expression, and `tqdm` under a multi-license expression). MPL is file-level copyleft; it does not automatically relicense the Gateway, but notices and source obligations apply to covered MPL files if modified and redistributed.
- Optional audio adds `soundfile@0.14.0`, whose Linux wheel bundles `libsndfile` (LGPL-2.1), `libmp3lame` (LGPL-2+) and `libmpg123` (LGPL-2.1), alongside other codec components. The optional audio lock is not installed by default. Before distributing a bundled audio runtime/wheel, preserve notices and LGPL text and provide a compliant corresponding-source/replacement or relinking mechanism; review each OS/architecture artifact.
- Other packages have Apache, BSD, ISC, MIT, PSF, Unlicense and multi-license expressions. Preserve their upstream notices as documented in `THIRD_PARTY_NOTICES.md`.

The Shadow Gateway source license is MIT and permits commercial use of the Gateway-owned code. It does not grant commercial rights to a provider API, model, model weights, SDK, dataset, trademark or hosted service. Each provider remains governed by its own terms. Combining provider endpoints into one Gateway does not combine or override those terms.

## Socket findings: disposition status

The supplied Socket screenshot showed aggregate counts for URL fragments, native code, `eval`, shell access, network, install scripts, environment access, filesystem access, AI anomalies and AI-identified potential vulnerabilities. It did not expose the affected package names, file paths, code snippets, advisories or package versions. Therefore those aggregate counts cannot responsibly be mapped to the seven npm packages or the 113 Python distributions audited here.

For the npm tree, the targeted source review above found no `eval`, shell, native code, network client or install script in the exact seven locked packages. This does not disposition Socket findings in the Python runtime or any packages outside this exact package tree. Obtain the full Socket export/package-level detail before marking those remaining alerts resolved. Native extensions in Python wheels must be assessed as part of each wheel's provenance and license/security review; native code alone is not evidence of malicious behavior.

## Release controls

1. Keep `npm audit --omit=dev` and the combined `pip-audit` run in the pre-release checklist.
2. Re-run audits whenever either lockfile or `package-lock.json` changes, and at each 1.0.0 RC.
3. Keep optional audio opt-in. Do not bundle its binaries into a commercial installer/image until LGPL redistribution requirements are satisfied for each target platform.
4. Preserve `THIRD_PARTY_NOTICES.md` and package-native license files in redistributed artifacts.
5. Re-triage Socket alerts by package/version/path, not aggregate counts. Escalate any confirmed advisory, suspicious network/shell behavior, unexpected install hook, or unexplained binary before release.
6. Do not change dependencies solely to silence a heuristic alert; require evidence, a compatibility test, regenerated hash locks and full CI.

## Validation performed on the same source baseline

- Node tests: 74/74 passed.
- Python unittest suite: 67/67 passed.
- Both public example config validators passed.
- `npm audit --omit=dev`: 0 vulnerabilities.
- `pip-audit`: 0 known vulnerabilities across 113 resolved distributions.
- `npm pack --dry-run`: passed, 44 files, package version 0.2.0.
- `git diff --check`: clean.
- Additional read-only source/AST inventory on the exact Linux Python 3.12 core lock: 112 distributions; 34 native extension files across 29 packages; dynamic-code/process/network/environment/filesystem/URL behavior mapped by package. This does not replace the missing package-level Socket export.
