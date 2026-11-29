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
| Socket heuristic alerts | Aggregate screenshot counts only; package-level findings/paths were not supplied | Not yet fully dispositioned. Counts alone cannot identify a vulnerable or malicious package |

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
