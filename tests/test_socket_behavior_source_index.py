"""Keep source-bearing Socket behavior alerts tied to the exact raw keys."""
import csv
import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
REGISTER = ROOT / "docs/project/socket-alert-register-2026-11-30.csv"
INDEX = ROOT / "docs/project/socket-behavior-source-index-2026-12-01.csv"
TYPES = {"shellAccess", "usesEval", "filesystemAccess", "networkAccess", "envVars"}


class SocketBehaviorSourceIndexTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with REGISTER.open(encoding="utf-8", newline="") as handle:
            cls.register = list(csv.DictReader(handle))
        with INDEX.open(encoding="utf-8", newline="") as handle:
            cls.rows = list(csv.DictReader(handle))

    def test_source_index_matches_every_path_bearing_behavior_key(self):
        expected = {
            row["alert_key"]: row for row in self.register
            if row["alert_type"] in TYPES and row["file_locations"].strip()
        }
        actual = {row["alert_key"]: row for row in self.rows}
        self.assertEqual(len(expected), 67)
        self.assertEqual(len(self.rows), 67)
        self.assertEqual(set(actual), set(expected))
        for key, row in actual.items():
            self.assertEqual(row["package"], expected[key]["package"], key)
            self.assertEqual(row["version"], expected[key]["version"], key)
            self.assertEqual(row["alert_type"], expected[key]["alert_type"], key)
            self.assertTrue(row["source_paths_and_offsets"].strip(), key)

    def test_raw_occurrences_and_policy_origin_are_preserved(self):
        self.assertEqual(sum(int(row["raw_occurrence_count"]) for row in self.rows), 536)
        for row in self.rows:
            self.assertEqual(row["policy_actions"], "ignore", row["alert_key"])
            self.assertEqual(row["action_source_types"], "org-policy", row["alert_key"])
            self.assertEqual(row["review_status_preserved"], "OPEN", row["alert_key"])

    def test_installed_source_hashes_are_well_formed_and_path_resolution_is_explicit(self):
        verified_ids = 0
        verified_files = 0
        absent_files = 0
        for row in self.rows:
            if "installed_exact_version_sha256_verified" in row["source_file_resolution"]:
                verified_ids += 1
            if "not_present_in_managed_runtime" in row["source_file_resolution"]:
                absent_files += row["source_file_resolution"].count("not_present_in_managed_runtime")
            for item in row["installed_source_sha256"].split("; ") if row["installed_source_sha256"] else []:
                self.assertRegex(item, r"sha256=[0-9a-f]{64}$", row["alert_key"])
                verified_files += 1
        self.assertEqual(verified_ids, 29)
        self.assertEqual(verified_files, 44)
        self.assertEqual(absent_files, 38)

    def test_scanner_name_aliases_do_not_replace_canonical_package_identity(self):
        aliases = {(row["source_package_name"], row["package"]) for row in self.rows if row["source_package_name"] != row["package"]}
        self.assertEqual(aliases, {("core", "@clack/core"), ("prompts", "@clack/prompts")})


if __name__ == "__main__":
    unittest.main()
