"""Evidence-preserving checks for current Socket license alert dispositions."""
import csv
import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
REGISTER = ROOT / "docs/project/socket-alert-register-2026-11-30.csv"
CROSSWALK = ROOT / "docs/project/socket-license-dispositions-2026-12-01.csv"


def canonical(name):
    return re.sub(r"[-_.]+", "-", name).lower()


class SocketLicenseCrosswalkTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with REGISTER.open(encoding="utf-8", newline="") as handle:
            cls.register = list(csv.DictReader(handle))
        with CROSSWALK.open(encoding="utf-8", newline="") as handle:
            cls.rows = list(csv.DictReader(handle))

    def test_every_current_license_alert_has_one_exact_crosswalk_row(self):
        expected = {
            row["alert_key"]: row for row in self.register
            if "license" in row["alert_type"].lower() or "license" in row["category"].lower()
        }
        actual = {row["alert_key"]: row for row in self.rows}
        self.assertEqual(len(expected), 57)
        self.assertEqual(len(self.rows), 57)
        self.assertEqual(len(actual), 57)
        self.assertEqual(set(actual), set(expected))

    def test_each_alert_matches_exact_notice_package_and_version(self):
        notice = (ROOT / "THIRD_PARTY_NOTICES.md").read_text(encoding="utf-8")
        entries = set()
        for line in notice.splitlines():
            if not line.startswith("|"):
                continue
            cells = [cell.strip() for cell in line.strip().strip("|").split("|")]
            if len(cells) >= 3 and cells[0] not in {"Distribution", "Additional audio distribution", "Package"} and cells[1] and cells[2] and set(cells[0]) - set("-: "):
                entries.add((canonical(cells[0]), cells[1]))
        for row in self.rows:
            self.assertIn((canonical(row["package"]), row["version"]), entries, row["alert_key"])
            self.assertTrue(row["notice_license_evidence"].strip())
            self.assertTrue(row["notice_section"].strip())
            self.assertTrue(row["notice_upstream_package"].strip())

    def test_exact_artifact_license_evidence_and_npm_distribution_scope_are_recorded(self):
        for row in self.rows:
            self.assertGreater(int(row["artifact_record_count"]), 0, row["alert_key"])
            self.assertTrue(row["artifact_kinds"].strip(), row["alert_key"])
            self.assertGreater(int(row["license_file_evidence_count"]), 0, row["alert_key"])
            self.assertTrue(row["license_file_evidence_sample"].strip(), row["alert_key"])
            self.assertEqual(row["npm_release_bundles_python_artifacts"], "false")
            self.assertEqual(
                row["license_review_status"],
                "artifact_license_paths_confirmed; not_bundled_by_npm; legal_interpretation_not_claimed",
            )
            self.assertEqual(row["review_status"], "OPEN")
            self.assertEqual(row["policy_action"], "ignore")
            self.assertNotIn("false_positive", row["license_review_status"])
            self.assertNotIn("resolved", row["license_review_status"])


if __name__ == "__main__":
    unittest.main()
