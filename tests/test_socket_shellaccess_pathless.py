"""Pin the source-location gap for Socket shell-access findings."""
import csv
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
REGISTER = ROOT / "docs/project/socket-alert-register-2026-11-30.csv"
CROSSWALK = ROOT / "docs/project/socket-shellaccess-pathless-2026-12-01.csv"


class SocketShellAccessPathlessTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with REGISTER.open(encoding="utf-8", newline="") as handle:
            cls.register = list(csv.DictReader(handle))
        with CROSSWALK.open(encoding="utf-8", newline="") as handle:
            cls.rows = list(csv.DictReader(handle))

    def test_all_pathless_shell_access_ids_match_the_raw_export(self):
        expected = {
            row["alert_key"]: row for row in self.register
            if row["alert_type"] == "shellAccess" and not row["file_locations"].strip()
        }
        actual = {row["alert_key"]: row for row in self.rows}
        self.assertEqual(len(expected), 47)
        self.assertEqual(len(self.rows), 47)
        self.assertEqual(set(actual), set(expected))
        for key, row in actual.items():
            self.assertEqual(row["package"], expected[key]["package"], key)
            self.assertEqual(row["version"], expected[key]["version"], key)

    def test_only_numpy_is_in_optional_audio_and_counts_are_repeated_occurrences(self):
        scopes = {scope: sum(row["lock_scope"] == scope for row in self.rows) for scope in {row["lock_scope"] for row in self.rows}}
        self.assertEqual(scopes, {"python-core": 46, "python-audio-only": 1})
        self.assertEqual(sum(int(row["raw_occurrences_without_file"]) for row in self.rows), 383)
        by_package = {row["package"]: int(row["raw_occurrences_without_file"]) for row in self.rows}
        self.assertEqual(by_package["numpy"], 66)
        self.assertEqual(by_package["cffi"], 100)
        self.assertEqual(by_package["websockets"], 69)
        self.assertEqual(by_package["uvloop"], 61)
        self.assertEqual(by_package["pywin32"], 21)

    def test_no_hidden_same_package_source_path_and_no_policy_suppression_relabeling(self):
        for row in self.rows:
            self.assertEqual(row["raw_occurrences_with_file_same_package"], "0", row["alert_key"])
            self.assertEqual(row["source_paths_elsewhere_in_same_package"], "", row["alert_key"])
            self.assertEqual(row["raw_actions"], "ignore", row["alert_key"])
            self.assertEqual(row["action_source_types"], "org-policy", row["alert_key"])
            self.assertEqual(row["review_status_preserved"], "OPEN", row["alert_key"])


if __name__ == "__main__":
    unittest.main()
