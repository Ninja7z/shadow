"""Evidence-preserving index checks for Socket GPT anomaly alerts."""
import csv
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
REGISTER = ROOT / "docs/project/socket-alert-register-2026-11-30.csv"
INDEX = ROOT / "docs/project/socket-gptanomaly-source-index-2026-12-01.csv"


class SocketGptAnomalySourceIndexTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with REGISTER.open(encoding="utf-8", newline="") as handle:
            cls.register = list(csv.DictReader(handle))
        with INDEX.open(encoding="utf-8", newline="") as handle:
            cls.rows = list(csv.DictReader(handle))

    def test_exact_gptanomaly_keys_match_the_register(self):
        expected = {row["alert_key"]: row for row in self.register if row["alert_type"] == "gptAnomaly"}
        actual = {row["alert_key"]: row for row in self.rows}
        # The reconciled 2026-12-01 raw export contains 288 stable IDs and
        # 538 package-level occurrences. Keep unique findings separate from repeats.
        self.assertEqual(len(expected), 288)
        self.assertEqual(len(self.rows), 288)
        self.assertEqual(sum(int(row["occurrences"]) for row in expected.values()), 538)
        self.assertEqual(sum(int(row["raw_occurrence_count"]) for row in self.rows), 538)
        self.assertEqual(set(actual), set(expected))
        for key, row in actual.items():
            self.assertEqual(row["package"], expected[key]["package"], key)
            self.assertEqual(row["version"], expected[key]["version"], key)
            self.assertGreater(int(row["raw_occurrence_count"]), 0, key)

    def test_index_preserves_source_evidence_and_open_status(self):
        self.assertGreaterEqual(sum(int(row["raw_occurrence_count"]) for row in self.rows), len(self.rows))
        self.assertTrue(any(row["props_keys"].strip() for row in self.rows))
        self.assertTrue(all(row["raw_scan_file"] == "shadow-socket-scan-9ee03f2d.json" for row in self.rows))
        self.assertEqual(len({row["raw_scan_sha256"] for row in self.rows}), 1)
        self.assertRegex(self.rows[0]["raw_scan_sha256"], r"^[0-9a-f]{64}$")
        action_sources = {source for row in self.rows for source in row["action_source_types"].split(";") if source}
        self.assertIn("org-policy", action_sources)
        for row in self.rows:
            self.assertEqual(row["review_status_preserved"], "OPEN", row["alert_key"])


if __name__ == "__main__":
    unittest.main()
