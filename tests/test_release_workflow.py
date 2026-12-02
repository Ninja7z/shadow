"""Guard the npm staged-publish channel selection for prereleases."""
from pathlib import Path
import unittest

ROOT = Path(__file__).resolve().parents[1]
WORKFLOW = ROOT / ".github" / "workflows" / "publish.yml"


class ReleaseWorkflowTests(unittest.TestCase):
    def test_prereleases_are_staged_on_beta_not_latest(self):
        workflow = WORKFLOW.read_text(encoding="utf-8")
        self.assertIn('if [[ "$PACKAGE_VERSION" == *-* ]]; then', workflow)
        self.assertIn("npm stage publish --tag beta", workflow)
        self.assertIn("npm stage publish --tag latest", workflow)

    def test_stage_only_workflow_keeps_manual_approval_boundary(self):
        workflow = WORKFLOW.read_text(encoding="utf-8")
        self.assertIn("npm stage publish", workflow)
        self.assertNotIn("npm publish", workflow)
        self.assertNotIn("npm dist-tag", workflow)
        self.assertNotIn("NODE_AUTH_TOKEN", workflow)


if __name__ == "__main__":
    unittest.main()
