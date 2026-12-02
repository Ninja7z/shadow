"""Guard the npm staged-publish channel selection for prereleases."""
from pathlib import Path
import json
import re
import unittest

ROOT = Path(__file__).resolve().parents[1]
WORKFLOW = ROOT / ".github" / "workflows" / "publish.yml"
PACKAGE = ROOT / "package.json"
CHANGELOG = ROOT / "CHANGELOG.md"


class ReleaseWorkflowTests(unittest.TestCase):
    def test_current_package_version_has_a_changelog_section(self):
        package = json.loads(PACKAGE.read_text(encoding="utf-8"))
        changelog = CHANGELOG.read_text(encoding="utf-8")
        version_heading = f"## [{package['version']}]"
        self.assertIn("## [Unreleased]", changelog)
        self.assertIn(version_heading, changelog)
        self.assertIn("CHANGELOG.md", package["files"])

    def test_prereleases_are_staged_on_beta_not_latest(self):
        workflow = WORKFLOW.read_text(encoding="utf-8")
        self.assertIn('if [[ "$PACKAGE_VERSION" == *-* ]]; then', workflow)
        self.assertIn("npm stage publish --tag beta", workflow)
        self.assertIn("npm stage publish --tag latest", workflow)

    def test_current_package_version_has_a_dated_changelog_section(self):
        version = json.loads(PACKAGE.read_text(encoding="utf-8"))["version"]
        changelog = CHANGELOG.read_text(encoding="utf-8")
        heading = rf"(?m)^## \[{re.escape(version)}\] - \d{{4}}-\d{{2}}-\d{{2}}$"
        self.assertRegex(changelog, heading)

    def test_changelog_is_included_in_the_published_npm_package(self):
        package = json.loads(PACKAGE.read_text(encoding="utf-8"))
        self.assertIn("CHANGELOG.md", package["files"])

    def test_asgi_security_runner_modules_are_in_the_npm_package(self):
        package = json.loads(PACKAGE.read_text(encoding="utf-8"))
        for path in (
            "scripts/shadow_litellm.py",
            "scripts/shadow_asgi.py",
            "scripts/shadow_request_policy.py",
        ):
            self.assertIn(path, package["files"])

    def test_release_tarball_rejects_bundled_runtime_and_native_dependency_artifacts(self):
        workflow = (ROOT / ".github" / "workflows" / "release-gates.yml").read_text(encoding="utf-8")
        self.assertIn("shadow-tarball-files.txt", workflow)
        self.assertIn("node_modules", workflow)
        self.assertIn(r"\.venv", workflow)
        self.assertIn(r"\.whl$", workflow)
        self.assertIn(r"\.so$", workflow)
        self.assertIn(r"\.dll$", workflow)
        self.assertIn(r"\.dylib$", workflow)

    def test_release_gate_runs_provider_protocols_through_shadow_security_runner(self):
        workflow = (ROOT / ".github" / "workflows" / "release-gates.yml").read_text(encoding="utf-8")
        self.assertIn("SHADOW_PYTHON:", workflow)
        self.assertIn("SHADOW_LITELLM_RUNNER: scripts/shadow_litellm.py", workflow)
        self.assertNotIn("SHADOW_LITELLM_EXECUTABLE:", workflow)

    def test_publisher_uses_a_pinned_npm_cli_without_install_scripts(self):
        workflow = WORKFLOW.read_text(encoding="utf-8")
        self.assertIn("npm install --global --ignore-scripts npm@12.2.3", workflow)
        self.assertNotIn("npm@latest", workflow)

    def test_stage_only_workflow_keeps_manual_approval_boundary(self):
        workflow = WORKFLOW.read_text(encoding="utf-8")
        self.assertIn("npm stage publish", workflow)
        self.assertNotIn("npm publish", workflow)
        self.assertNotIn("npm dist-tag", workflow)
        self.assertNotIn("NODE_AUTH_TOKEN", workflow)


if __name__ == "__main__":
    unittest.main()
