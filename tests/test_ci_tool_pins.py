"""Keep GitHub Actions bootstrap tooling aligned with the shipped installer."""
import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
WORKFLOWS = (
    ".github/workflows/linux-ci.yml",
    ".github/workflows/windows-ci.yml",
    ".github/workflows/macos-ci.yml",
    ".github/workflows/release-gates.yml",
    ".github/workflows/dependency-audit.yml",
    ".github/workflows/provider-catalog-validation.yml",
)


class CiToolPinTests(unittest.TestCase):
    def test_every_github_actions_workflow_is_valid_yaml(self):
        import yaml

        workflow_dir = ROOT / ".github" / "workflows"
        paths = sorted(workflow_dir.glob("*.yml")) + sorted(workflow_dir.glob("*.yaml"))
        self.assertTrue(paths, "GitHub Actions workflows should exist")
        for path in paths:
            with self.subTest(workflow=path.name):
                yaml.safe_load(path.read_text(encoding="utf-8"))

    def test_uv_ci_version_matches_the_runtime_installer_and_is_wheel_only(self):
        installer = (ROOT / "src/installer.js").read_text(encoding="utf-8")
        match = re.search(r"const UV_VERSION = '([^']+)'", installer)
        self.assertIsNotNone(match, "UV_VERSION must remain explicit in the installer")
        uv_version = match.group(1)
        for relative in WORKFLOWS:
            workflow = (ROOT / relative).read_text(encoding="utf-8")
            self.assertIn(f"uv=={uv_version}", workflow, relative)
            self.assertIn("--only-binary=:all:", workflow, relative)
            self.assertIn("--no-deps", workflow, relative)

    def test_ci_pyyaml_version_matches_the_runtime_hash_lock(self):
        lock = (ROOT / "requirements.lock").read_text(encoding="utf-8")
        line = next(line for line in lock.splitlines() if line.startswith("pyyaml=="))
        pyyaml_version = line.split("==", 1)[1].split()[0]
        for relative in WORKFLOWS[:3]:
            workflow = (ROOT / relative).read_text(encoding="utf-8")
            self.assertIn(f"PyYAML=={pyyaml_version}", workflow, relative)
            self.assertIn("--only-binary=:all:", workflow, relative)
            self.assertIn("--no-deps", workflow, relative)
            self.assertNotIn("PyYAML>=", workflow, relative)

    def test_staged_publisher_uses_the_pinned_npm_cli(self):
        workflow = (ROOT / ".github/workflows/publish.yml").read_text(encoding="utf-8")
        self.assertIn("npm install --global --ignore-scripts npm@12.2.3", workflow)
        self.assertNotIn("npm@latest", workflow)

    def test_all_six_ci_workflows_use_exact_uv_bootstrap_pin(self):
        for relative in WORKFLOWS:
            workflow = (ROOT / relative).read_text(encoding="utf-8")
            self.assertIn("uv==0.13.9", workflow, relative)


if __name__ == "__main__":
    unittest.main()
