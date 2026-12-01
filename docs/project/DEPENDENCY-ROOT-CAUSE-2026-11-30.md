# Shadow runtime dependency root-cause and trim (2026-11-30)

## Root cause

The extra runtime integrations were not injected by an unknown process. They were explicitly added to `requirements.txt` by commit `916ed1f` (`fix(packaging): use commercial MIT and lean proxy runtime`, 2026-11-28). That change replaced the upstream `litellm[proxy]` umbrella extra with a hand-selected list, but the list still included several optional integrations copied from the broad proxy feature set.

The resulting `requirements.lock` pinned 116 Python distributions. Socket's raw export showed 125 unique package identities across the Python locks and npm lock; it also included the optional audio lock.

## What was removed from the default runtime

The current Shadow config has 48 deployments and no Azure AD token, Azure Blob cache/storage, Polars reporting/export, or Pyroscope profiler configuration. The project source also has no direct imports of those integrations. The running 48-deployment config has zero Azure/AWS deployments, no Polars reporting integration, and no Pyroscope profiler configuration. The following explicit roots were therefore removed from `requirements.txt`, and the lock was regenerated with hashes:

- `azure-identity` and `azure-storage-blob` (plus `azure-core`, `isodate`, `msal`, and `msal-extensions` transitives)
- `polars` (plus `polars-runtime-32`)
- `pyroscope-io`

This removes nine package identities from the core lock: 116 -> 107. The clean Linux install resolves 103 distributions from the 107 pinned core entries (platform markers account for the difference). The active managed environment was synchronized to this lock; a pre-change package freeze was saved at `~/.shadow/.cache/pre-prune-freeze-20261130.txt` for audit/rollback reference.

## What remains, and why

- `mcp` and `expression` remain because LiteLLM 1.111.0 imports both unconditionally while importing the proxy server. This was tested one at a time in disposable clean environments: removing `mcp` fails at `proxy_server.py → mcp_server/catalog.py → mcp.shared.exceptions`; removing `expression` fails at `mcp_server/outbound_credentials/types.py`. With both present, `from litellm.proxy.proxy_server import app` succeeds. Shadow's own MCP Hub remains separate; their presence is an upstream LiteLLM import-time dependency, not proof that Shadow has an MCP server enabled.
- `boto3` remains because LiteLLM 1.111.0 declares it as an unconditional package dependency (and again in its proxy extra). It is not an independently injected Shadow integration.
- `numpy` and `soundfile` remain only in the separate optional audio lock. They are not installed in the standard runtime. The optional lock is still tracked and audited rather than silently ignored.

## Validation

- Fresh isolated install from the regenerated core lock with `--require-hashes --only-binary=:all:` succeeded.
- LiteLLM 1.111.0 proxy started against the existing private config, served `/health/readiness`, and loaded all 48 model deployments without changing provider credentials or config.
- Live managed environment synchronized to the pruned lock; systemd service returned active and readiness healthy on `127.0.0.1:4000`.
- Python unit tests: 109 passed.
- Node CLI tests: 104 passed.
- Third-party notice inventory validator: passed (107 core pins, 2 optional audio additions, 7 npm packages).
- At the time of this 2026-11-30 audit snapshot, `pip-audit` across core and optional audio locks reported no known vulnerabilities. A newly published semver advisory was detected by the 2026-12-01 workflow and is recorded separately in `DEPENDENCY-SECURITY-AUDIT-2026-12-01.md`; do not reuse this historical result as the current audit status.

This is a dependency-scope reduction, not a claim that every Socket alert is resolved. PyYAML remains a core dependency; NumPy remains in the optional audio lock. Socket policy suppression (`ignore`) is not remediation.


## Reconciliation against the original Socket export

The original scan `3a1157d0-8cb3-44c9-8c5b-4bc07b62fe3b` was re-aggregated by exact package/version and alert key on 2026-11-30. It contained 2,797 package records, 125 unique package identities, 956 unique alert IDs and 8,213 alert occurrences.

| Dependency group in the old scan | Unique alert IDs | Alert occurrences | Relevant finding types |
|---|---:|---:|---|
| Nine integrations removed from the default core lock (Azure/MSAL, Polars and Pyroscope) | 45 | 86 | 8 `gptAnomaly`, 2 `gptSecurity`; zero `potentialVulnerability` |
| Optional audio packages (`numpy` + `soundfile`) | 147 | 937 | 30 `potentialVulnerability`, 72 `gptAnomaly`, 19 `gptSecurity` |
| Full old export | 956 | 8,213 | 47 `potentialVulnerability`, 296 `gptAnomaly`, 36 `gptSecurity` |

All 45 alert IDs attributed to the nine removed core packages were exclusive to those packages; none was shared with a retained package. The optional-audio group’s 147 IDs were also exclusive to `numpy` / `soundfile`. The two packages are intentionally supported only through `requirements-audio.lock`; they are not installed in the default runtime. The full-source Socket scan includes optional lock files, so these alerts remain visible in a full-project scan even though they are not part of the default runtime.

The 47 historical `potentialVulnerability` IDs have an exact attribution: 30 belong to `numpy==2.5.5` in the optional audio lock and 17 to `pyyaml==6.0.4` in the core lock. The NumPy alerts describe F2PY/Meson source-build helpers; the supported audio install uses hash-locked wheels only (`--only-binary=:all:`), so those source-build hooks are not executed. The PyYAML alerts describe generic `FullConstructor` / `UnsafeConstructor` support. Shadow’s loader uses `yaml.safe_load`, and the existing regression test verifies that `!!python/object/apply` is rejected. These are Socket source-pattern findings, not 47 confirmed CVEs; pip-audit reports zero known advisories across the core and optional audio locks.

The new temporary Socket scan is now complete. It was created for branch `security/minimal-proxy-runtime-trim` with `tmp=true`, accepted 14 files, and did not replace the main alerts-page scan. Scan ID: `9ee03f2d-2917-439d-a129-820843f7f7a9` ([temporary report](https://socket.dev/dashboard/org/cristnzx/sbom/9ee03f2d-2917-439d-a129-820843f7f7a9)).

The raw new scan contains 2,770 package records, 116 unique package identities, 911 unique alert IDs and 8,127 alert occurrences. A key-by-key comparison against the old export confirms **45 old IDs removed and zero new IDs introduced**. The 45 removed IDs are exactly the findings attributed to the nine deleted package identities. The other 911 IDs are the unchanged intersection with the old export.

All 911 raw alert entries in the new scan still carry `action: ignore` from `org-policy`: 633 low and 278 middle severity. The new raw type counts include 288 `gptAnomaly`, 34 `gptSecurity` and the same 47 `potentialVulnerability` IDs (30 NumPy / 17 PyYAML). The Socket dashboard's Active view shows zero, and the default `warn` report is empty, **because the organization policy ignores these findings**. This is not 911 remediations or a zero-finding scan. The all-level scan view was retrieved separately to expose the ignored findings. The PR’s Socket pull-request check also reports **No new dependency alerts** compared with the target branch.
