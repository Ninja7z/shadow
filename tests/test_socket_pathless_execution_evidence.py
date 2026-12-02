"""Keep source-location gaps explicit for execution-related Socket findings."""
import csv
import unittest
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
REGISTER = ROOT / "docs/project/socket-alert-register-2026-11-30.csv"
CROSSWALK = ROOT / "docs/project/socket-pathless-execution-evidence-2026-12-02.csv"
EXECUTION_TYPES = {
    "shellAccess", "usesEval", "envVars", "filesystemAccess",
    "networkAccess", "installScripts", "hasNativeCode",
}
EXPECTED_BY_TYPE = {
    "shellAccess": 47,
    "usesEval": 30,
    "envVars": 13,
    "filesystemAccess": 70,
    "networkAccess": 37,
    "installScripts": 0,
    "hasNativeCode": 6,
}


class SocketPathlessExecutionEvidenceTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with REGISTER.open(encoding="utf-8", newline="") as handle:
            cls.register = list(csv.DictReader(handle))
        with CROSSWALK.open(encoding="utf-8", newline="") as handle:
            cls.rows = list(csv.DictReader(handle))

    def test_crosswalk_covers_every_execution_key_without_a_source_location(self):
        expected = {
            row["alert_key"]: row for row in self.register
            if row["alert_type"] in EXECUTION_TYPES and not row["file_locations"].strip()
        }
        actual = {row["alert_key"]: row for row in self.rows}
        self.assertEqual(len(expected), 203)
        self.assertEqual(len(self.rows), 203)
        self.assertEqual(len(actual), 203)
        self.assertEqual(set(actual), set(expected))

    def test_pathless_category_counts_match_the_raw_register(self):
        self.assertEqual(dict(Counter(row["alert_type"] for row in self.rows)), {
            key: value for key, value in EXPECTED_BY_TYPE.items() if value
        })

    def test_missing_source_evidence_is_never_marked_benign_or_closed(self):
        for row in self.rows:
            with self.subTest(alert_key=row["alert_key"]):
                self.assertEqual(row["source_location"], "")
                self.assertEqual(row["source_snippet"], "")
                self.assertEqual(int(row["raw_occurrences_with_file"]), 0)
                self.assertEqual(int(row["raw_occurrences_without_file"]), int(row["raw_occurrences"]))
                self.assertEqual(row["disposition"], "unresolved_missing_source_evidence")
                self.assertEqual(row["review_status"], "OPEN")
                self.assertEqual(row["policy_action"], "ignore")
                self.assertNotIn("false_positive", row["disposition"])
                self.assertNotEqual(row["disposition"], "resolved")


if __name__ == "__main__":
    unittest.main()
