# Releasing Shadow

Shadow releases use npm Trusted Publishing (GitHub Actions OIDC) and npm staged publishing. The workflow never publishes directly or changes an already-published dist-tag by hand. It stages prereleases with the `beta` dist-tag and stable versions with `latest`; npm applies the selected tag only when a maintainer approves the staged package. Python runtime dependencies are installed from the universal, hash-verified `requirements.lock` and wheel files only (`--only-binary=:all:`); supported releases must not silently execute dependency source-build hooks. Update that lock only after exercising the supported platforms.

## Release checklist

1. Update `version` in `package.json` and `package-lock.json` together, add a dated entry for that exact version at the top of `CHANGELOG.md`, and keep the release notes aligned. The release gate fails if the package version has no matching changelog section; `CHANGELOG.md` is included in the npm tarball.
2. When changing Python dependencies, update `requirements.txt` and `requirements.constraints.txt`, then regenerate the universal hash lock with `uv pip compile requirements.txt --constraint requirements.constraints.txt --universal --python-version 3.12 --generate-hashes --output-file requirements.lock`.
3. Verify the lock without changing the current environment: `uv pip install --python <shadow-python> --dry-run --require-hashes --only-binary=:all: -r requirements.lock`.
4. Run `python scripts/validate_third_party_notices.py` to verify every pinned Python core/audio and npm dependency version has a matching row in `THIRD_PARTY_NOTICES.md`. This is a coverage check only; it does not interpret license compatibility or replace inspection of upstream license/NOTICE files and bundled binaries.
5. Run `npm test`, the complete Python unit suite, both configuration validators, the safe smoke test, the provider policy/catalog checks, all 14 text/tool route mocks across 12 LiteLLM adapter types, OpenAI/Anthropic bridge tests, the five-client cross-platform E2E workflow, and `npm pack --dry-run`.
6. Build the actual versioned tarball with `npm pack`, inspect its file list, install that tarball into a clean temporary npm prefix, and verify every installed CLI shim, package version, `--help`, and read-only `doctor`. In Linux CI, also run `node scripts/verify-packaged-web-shadow.mjs <installed-package>/bin/shadow.js` to exercise the installed dashboard, its real loopback socket, Host/Origin protections, secret filtering and GET/HEAD-only route policy. Do not install the package under test from the registry.
7. Commit the release and push `main`. The reusable `.github/workflows/release-gates.yml` must pass on the release candidate before tagging: it repeats npm/Python advisory audits, third-party notice coverage, complete Node/Python suites, pinned LiteLLM catalog/provider/protocol tests, configuration validation and clean tarball/CLI/web diagnostics.
8. Create and push the matching tag: `v<package-version>` (for example, `v1.0.0`).
9. GitHub Actions runs `.github/workflows/publish.yml`, which calls the same release-gates workflow again and verifies that the tag matches `package.json`. It stages prereleases with `npm stage publish --tag beta` and stable versions with `npm stage publish --tag latest`. npm requires an explicit tag for prerelease versions.
10. Review the staged package in npm, inspect its contents, and approve it with 2FA. Staging is not public; the selected dist-tag is applied only after approval.
11. Verify the live version and channel after approval. A beta should appear under `beta` while the stable `latest` tag remains on the last stable version.

## Legacy version update notice

Versions through **0.1.6** (including prereleases below **0.1.7**) predate the built-in CLI update checker. After authenticating as an npm package owner, apply a registry deprecation notice to those releases.

Run **npm login**, then **npm run deprecate:legacy**.

The script first checks npm whoami and the live latest dist-tag, then applies npm deprecate for the range shadow-gateway@<0.1.7. npm shows the notice when users install one of these old versions and on each deprecated version's npm page. This does not change existing installed binaries, so a user who already has an old CLI must still invoke npm to install the latest release. The command does not unpublish versions, replace tarballs, publish a new package, or change dist-tags.

To inspect the exact registry change without credentials or writes, run **npm run deprecate:legacy -- --plan**.

When npm requires 2FA, the helper detects npm's official WebAuthn challenge, opens the npm authorization page in the browser, and polls the official registry completion endpoint for the short-lived token. Approve with the registered passkey/security key (for example, the Google Password Manager prompt on the phone). The token stays in process memory and is passed only to the retrying npm process; inherited stale npm_config_otp values are removed. Do not copy a passkey or enter a password as an OTP.

## Trusted publisher configuration

- Publisher: GitHub Actions
- Owner: `Ninja7z`
- Repository: `shadow`
- Workflow filename: `publish.yml`
- Environment: empty
- Allowed actions: `npm stage publish` only
- Package publishing access: require 2FA and disallow bypass tokens

The first successful staged publish from this workflow validates the trusted publisher. Keep the trusted-publisher fields aligned with the workflow identity; npm treats them as immutable after creation.

## Safety notes

- Never add an npm write token to GitHub secrets for this workflow. OIDC is the authentication mechanism.
- Do not add `npm publish`, `npm dist-tag`, or `NODE_AUTH_TOKEN` to the workflow.
- Prerelease staging must use the explicit `beta` tag; stable staging uses `latest`. A maintainer still has to approve the staged package with 2FA before it reaches the registry.
- Never publish a release tag until the package version, lockfile, tests, and contents have been reviewed.
