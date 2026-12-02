"""Stable, privacy-preserving mapping of Socket URL-string alerts."""
import csv
import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
REGISTER = ROOT / "docs/project/socket-alert-register-2026-11-30.csv"
CROSSWALK = ROOT / "docs/project/socket-urlstrings-hosts-2026-12-01.csv"


class SocketUrlStringsCrosswalkTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with REGISTER.open(encoding="utf-8", newline="") as handle:
            cls.register = list(csv.DictReader(handle))
        with CROSSWALK.open(encoding="utf-8", newline="") as handle:
            cls.rows = list(csv.DictReader(handle))

    def test_all_177_url_string_keys_are_mapped_exactly_once(self):
        expected = {row["alert_key"] for row in self.register if row["alert_type"] == "urlStrings"}
        actual = [row["alert_key"] for row in self.rows]
        self.assertEqual(len(expected), 177)
        self.assertEqual(len(actual), 177)
        self.assertEqual(len(set(actual)), 177)
        self.assertEqual(set(actual), expected)

    def test_raw_scan_totals_and_provenance_are_consistent(self):
        self.assertEqual(sum(int(row["alert_instances"]) for row in self.rows), 1325)
        self.assertEqual(sum(int(row["url_value_count"]) for row in self.rows), 25397)
        self.assertTrue(all(row["raw_scan_file"] == "shadow-socket-scan-9ee03f2d.json" for row in self.rows))
        hashes = {row["raw_scan_sha256"] for row in self.rows}
        self.assertEqual(len(hashes), 1)
        self.assertRegex(next(iter(hashes)), r"^[0-9a-f]{64}$")

    def test_crosswalk_stores_hosts_not_raw_urls_and_keeps_alerts_open(self):
        for row in self.rows:
            self.assertEqual(row["disposition"], "OPEN_url_literal_not_proof_of_connection")
            self.assertNotIn("https://", row["top_hosts"])
            self.assertNotIn("?", row["top_hosts"])
            self.assertNotIn("/", row["top_hosts"])
            self.assertGreaterEqual(int(row["unique_host_count"]), 1)

    def test_local_fixture_and_metadata_hosts_are_explicitly_preserved(self):
        combined = "\n".join(
            row["top_hosts"] + row["loopback_hosts"] + row["private_or_link_local_hosts"] + row["example_or_test_hosts"] + row["metadata_ip_hosts"]
            for row in self.rows
        )
        for host in ("127.0.0.1", "0.0.0.0", "169.254.169.254", "attacker.invalid", "reader.invalid"):
            self.assertIn(host, combined)
        botocore = [row for row in self.rows if row["package"] == "botocore"]
        self.assertTrue(any("169.254.169.254" in row["metadata_ip_hosts"] for row in botocore))


if __name__ == "__main__":
    unittest.main()
