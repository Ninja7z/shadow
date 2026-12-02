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
    def test_every_external_github_action_uses_an_immutable_commit_sha(self):
        pattern = re.compile(r"^[0-9a-f]{40}$")
        workflow_dir = ROOT / ".github" / "workflows"
        paths = sorted(workflow_dir.glob("*.yml")) + sorted(workflow_dir.glob("*.yaml"))
        for path in paths:
            workflow = path.read_text(encoding="utf-8")
            for line in workflow.splitlines():
                if "uses:" not in line:
                    continue
                reference = line.split("uses:", 1)[1].strip().split()[0]
                if reference.startswith("./"):
                    continue
                self.assertIn("@", reference, f"missing action ref in {path.name}: {line}")
                action, ref = reference.rsplit("@", 1)
                self.assertRegex(ref, pattern, f"mutable action ref in {path.name}: {action}@{ref}")
                self.assertRegex(line, r"#[ ]+v[0-9]", f"version comment needed for Dependabot in {path.name}: {line}")

    def test_workflows_use_one_consistent_immutable_pin_per_action(self):
        pins = {}
        versions = {}
        workflow_dir = ROOT / ".github" / "workflows"
        paths = sorted(workflow_dir.glob("*.yml")) + sorted(workflow_dir.glob("*.yaml"))
        for path in paths:
            for line in path.read_text(encoding="utf-8").splitlines():
                if "uses:" not in line:
                    continue
                reference = line.split("uses:", 1)[1].strip().split()[0]
                if reference.startswith("./"):
                    continue
                action, sha = reference.rsplit("@", 1)
                comment = line.split("#", 1)[1].strip() if "#" in line else ""
                pins.setdefault(action, set()).add(sha)
                versions.setdefault(action, set()).add(comment)
        for action, action_pins in pins.items():
            self.assertEqual(len(action_pins), 1, f"inconsistent SHA pin for {action}: {action_pins}")
            self.assertEqual(len(versions[action]), 1, f"inconsistent action version comments for {action}")
            self.assertRegex(next(iter(versions[action])), r"^v[0-9]+(?:\.[0-9]+){0,2}$", action)

    def test_dependabot_tracks_github_actions_and_npm_weekly_without_auto_merge(self):
        import yaml
        config = yaml.safe_load((ROOT / ".github/dependabot.yml").read_text(encoding="utf-8"))
        updates = {item["package-ecosystem"]: item for item in config["updates"]}
        self.assertEqual(set(updates), {"github-actions", "npm"})
        for ecosystem, item in updates.items():
            self.assertEqual(item["schedule"]["interval"], "weekly", ecosystem)
            self.assertEqual(item["open-pull-requests-limit"], 5, ecosystem)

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

    def test_python_dependency_auditor_is_pinned_in_both_security_gates(self):
        for relative in (".github/workflows/dependency-audit.yml", ".github/workflows/release-gates.yml"):
            workflow = (ROOT / relative).read_text(encoding="utf-8")
            self.assertIn('uvx --from "pip-audit==2.10.1" pip-audit', workflow, relative)
            self.assertNotIn("uvx --from pip-audit ", workflow, relative)

    def test_all_six_ci_workflows_use_exact_uv_bootstrap_pin(self):
        for relative in WORKFLOWS:
            workflow = (ROOT / relative).read_text(encoding="utf-8")
            self.assertIn("uv==0.13.9", workflow, relative)


if __name__ == "__main__":
    unittest.main()
