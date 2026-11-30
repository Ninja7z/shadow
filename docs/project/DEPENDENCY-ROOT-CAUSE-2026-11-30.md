# Shadow runtime dependency root-cause and trim (2026-11-30)

## Root cause

The extra runtime integrations were not injected by an unknown process. They were explicitly added to `requirements.txt` by commit `916ed1f` (`fix(packaging): use commercial MIT and lean proxy runtime`, 2026-11-28). That change replaced the upstream `litellm[proxy]` umbrella extra with a hand-selected list, but the list still included several optional integrations copied from the broad proxy feature set.

The resulting `requirements.lock` pinned 116 Python distributions. Socket's raw export showed 125 unique package identities across the Python locks and npm lock; it also included the optional audio lock.

## What was removed from the default runtime

The current Shadow config has 48 deployments and no Azure AD token, Azure Blob cache/storage, Polars reporting/export, or Pyroscope profiler configuration. The project source also has no direct imports of those integrations. The following explicit roots were therefore removed from `requirements.txt`, and the lock was regenerated with hashes:

- `azure-identity` and `azure-storage-blob` (plus `azure-core`, `isodate`, `msal`, and `msal-extensions` transitives)
- `polars` (plus `polars-runtime-32`)
- `pyroscope-io`

This removes nine package identities from the core lock: 116 -> 107. The clean install for Linux resolves 103 distributions due to platform markers. The active managed environment was synchronized to this lock; a pre-change package freeze was saved at `~/.shadow/.cache/pre-prune-freeze-20261130.txt` for audit/rollback reference.

## What remains, and why

- `mcp` and `expression` remain because LiteLLM 1.111.0 imports its MCP server database / outbound-credential modules while importing the proxy server, even when Shadow has no MCP server configured. A clean-runtime startup test without `expression` failed at that import chain; with both dependencies present the gateway started and passed readiness. Shadow's own MCP Hub remains a separate component; this is an upstream LiteLLM import-time dependency, not proof that Shadow has an MCP server enabled.
- `boto3` remains because it is a base dependency declared by LiteLLM itself and is needed for AWS/Bedrock provider support.
- `numpy` and `soundfile` remain only in the separate optional audio lock. They are not installed in the standard runtime. The optional lock is still tracked and audited rather than silently ignored.

## Validation

- Fresh isolated install from the regenerated core lock with `--require-hashes --only-binary=:all:` succeeded.
- LiteLLM 1.111.0 proxy started against the existing private config, served `/health/readiness`, and loaded all 48 model deployments without changing provider credentials or config.
- Live managed environment synchronized to the pruned lock; systemd service returned active and readiness healthy on `127.0.0.1:4000`.
- Python unit tests: 97 passed.
- Node CLI tests: 102 passed.
- Third-party notice inventory validator: passed (107 core pins, 2 optional audio additions, 7 npm packages).
- `pip-audit` across core and optional audio locks: no known vulnerabilities found.

This is a dependency-scope reduction, not a claim that every Socket alert is resolved. PyYAML remains a core dependency; NumPy remains in the optional audio lock. Socket policy suppression (`ignore`) is not remediation.
