import unittest

from scripts.socket_export_ledger import build_ledger


class SocketExportLedgerTests(unittest.TestCase):
    def test_deduplicates_ids_but_preserves_occurrences_and_locations(self):
        payload = {"data": [
            {"type": "pypi", "namespace": "", "name": "demo", "version": "1.0", "alerts": [
                {"key": "same", "type": "gptAnomaly", "category": "supplyChainRisk", "severity": "low", "action": "ignore", "actionSource": {"type": "org-policy"}, "file": "a.py", "start": 1, "end": 2, "props": {"x": 1}},
                {"key": "same", "type": "gptAnomaly", "category": "supplyChainRisk", "severity": "low", "action": "ignore", "actionSource": {"type": "org-policy"}, "file": "b.py", "start": 3, "end": 4, "props": {"x": 1}},
            ]},
            {"type": "npm", "namespace": "@scope", "name": "pkg", "version": "2.0", "alerts": [
                {"key": "other", "type": "potentialVulnerability", "category": "supplyChainRisk", "severity": "middle", "action": "ignore", "actionSource": {"type": "org-policy"}, "file": "index.js", "start": 5, "end": 6, "props": {}}
            ]},
        ]}
        rows, summary = build_ledger(payload)
        self.assertEqual(len(rows), 2)
        self.assertEqual(summary["alert_occurrences"], 3)
        self.assertEqual(summary["unique_finding_ids"], 2)
        self.assertEqual(summary["unique_packages"], 2)
        self.assertEqual(rows[0]["occurrences"], "2")
        self.assertEqual(len(rows[0]["locations"].split(" | ")), 2)
        self.assertTrue(summary["all_ids_action_ignore"])
        self.assertTrue(summary["all_ids_policy_action"])

    def test_rejects_payload_without_data_array(self):
        with self.assertRaises(ValueError):
            build_ledger({"results": []})

    def test_policy_suppression_is_not_written_as_resolved(self):
        payload = {"data": [{"type": "npm", "name": "x", "version": "1", "alerts": [
            {"key": "x", "type": "usesEval", "action": "ignore", "actionSource": {"type": "org-policy"}}
        ]}]}
        rows, _ = build_ledger(payload)
        self.assertIn("OPEN", rows[0]["disposition"])


if __name__ == "__main__":
    unittest.main()
