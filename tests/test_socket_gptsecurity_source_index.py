"""Evidence-preserving index checks for Socket gptSecurity alert keys."""
import csv
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
REGISTER = ROOT / "docs/project/socket-alert-register-2026-11-30.csv"
INDEX = ROOT / "docs/project/socket-gptsecurity-source-index-2026-12-01.csv"


class SocketGptSecuritySourceIndexTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with REGISTER.open(encoding="utf-8", newline="") as handle:
            cls.register = list(csv.DictReader(handle))
        with INDEX.open(encoding="utf-8", newline="") as handle:
            cls.rows = list(csv.DictReader(handle))

    def test_exact_gptsecurity_keys_packages_and_versions(self):
        expected = {row["alert_key"]: row for row in self.register if row["alert_type"] == "gptSecurity"}
        actual = {row["alert_key"]: row for row in self.rows}
        self.assertEqual(len(expected), 34)
        self.assertEqual(len(self.rows), 34)
        self.assertEqual(set(actual), set(expected))
        for key, row in actual.items():
            self.assertEqual(row["package"], expected[key]["package"], key)
            self.assertEqual(row["version"], expected[key]["version"], key)

    def test_raw_occurrences_and_installed_source_resolution_are_preserved(self):
        self.assertEqual(sum(int(row["raw_occurrence_count"]) for row in self.rows), 42)
        self.assertEqual(sum("installed_exact_version_sha256_verified" in row["source_file_resolution"] for row in self.rows), 9)
        self.assertEqual(sum("not_present_in_managed_runtime" in row["source_file_resolution"] for row in self.rows), 25)
        for row in self.rows:
            self.assertTrue(row["source_paths_and_offsets"].strip(), row["alert_key"])
            for item in row["installed_source_sha256"].split("; ") if row["installed_source_sha256"] else []:
                self.assertRegex(item, r"sha256=[0-9a-f]{64}$", row["alert_key"])

    def test_latest_export_has_raw_scan_provenance(self):
        self.assertTrue(all(row["raw_scan_file"] == "shadow-socket-scan-9ee03f2d.json" for row in self.rows))
        hashes = {row["raw_scan_sha256"] for row in self.rows}
        self.assertEqual(len(hashes), 1)
        self.assertRegex(next(iter(hashes)), r"^[0-9a-f]{64}$")

    def test_latest_export_is_joined_to_the_prior_per_key_source_review(self):
        prior_path = ROOT / "docs/project/socket-gpt-security-dispositions-2026-11-30.csv"
        with prior_path.open(encoding="utf-8", newline="") as handle:
            prior = {row["alert_key"]: row for row in csv.DictReader(handle)}
        self.assertEqual(set(prior), {row["alert_key"] for row in self.rows})
        for row in self.rows:
            old = prior[row["alert_key"]]
            self.assertEqual(row["prior_evidence_review_status"], "source_reviewed")
            self.assertEqual(row["prior_source_risk"], old["source_risk"])
            self.assertEqual(row["prior_gateway_reachability"], old["gateway_reachability"])
            self.assertEqual(row["prior_supported_path_control"], old["supported_path_control"])
            self.assertEqual(row["prior_disposition"], old["disposition"])
            self.assertTrue(row["prior_verification_evidence"].strip(), row["alert_key"])

    def test_source_export_has_no_explanation_or_risk_and_does_not_close_alerts(self):
        for row in self.rows:
            self.assertEqual(row["risk_values"], "", row["alert_key"])
            self.assertEqual(row["raw_note_present"], "false", row["alert_key"])
            self.assertEqual(row["policy_actions"], "ignore", row["alert_key"])
            self.assertEqual(row["action_source_types"], "org-policy", row["alert_key"])
            self.assertEqual(row["review_status_preserved"], "OPEN", row["alert_key"])


if __name__ == "__main__":
    unittest.main()
