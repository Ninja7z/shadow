import contextlib
import csv
import io
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from scripts.socket_export_ledger import build_ledger, main


def alert(key, *, file=None, start=None, end=None, action="ignore", props=None):
    return {
        "key": key,
        "type": "gptAnomaly",
        "category": "supplyChainRisk",
        "severity": "low",
        "action": action,
        "actionSource": {"type": "org-policy"},
        "file": file,
        "start": start,
        "end": end,
        "props": props or {},
    }


class SocketExportLedgerTests(unittest.TestCase):
    def test_deduplicates_keys_and_preserves_full_register_evidence(self):
        payload = {
            "data": [
                {
                    "id": "record-1",
                    "type": "npm",
                    "namespace": "@scope",
                    "name": "pkg",
                    "version": "2.0",
                    "manifestFiles": [{"file": "package.json"}, {"file": "package-lock.json"}],
                    "alerts": [alert("same", file="dist/a.js", start=1, end=2)],
                },
                {
                    "id": "record-2",
                    "type": "npm",
                    "namespace": "@scope",
                    "name": "pkg",
                    "version": "2.0",
                    "manifestFiles": [{"file": "package-lock.json"}, {"file": "pnpm-lock.yaml"}],
                    "alerts": [alert("same", file="dist/b.js", start=3, end=4)],
                },
            ]
        }

        rows, summary = build_ledger(payload)

        self.assertEqual(len(rows), 1)
        row = rows[0]
        self.assertEqual(row["alert_key"], "same")
        self.assertEqual(row["ecosystem"], "npm")
        self.assertEqual(row["package"], "@scope/pkg")
        self.assertEqual(row["version"], "2.0")
        self.assertEqual(row["occurrences"], "2")
        self.assertEqual(row["package_record_id_count"], "2")
        self.assertEqual(row["manifest_files"], "package-lock.json;package.json;pnpm-lock.yaml")
        self.assertEqual(row["file_locations"], "dist/a.js:1-2;dist/b.js:3-4")
        self.assertEqual(row["review_status"], "OPEN")
        self.assertEqual(summary["raw_package_records"], 2)
        self.assertEqual(summary["unique_package_identities"], 1)
        self.assertEqual(summary["alert_occurrences"], 2)
        self.assertEqual(summary["unique_alert_keys"], 1)

    def test_missing_file_locations_remain_empty_instead_of_fabricating_ranges(self):
        payload = {
            "data": [
                {
                    "id": "record-1",
                    "type": "pypi",
                    "name": "demo",
                    "version": "1.0",
                    "alerts": [alert("no-location")],
                }
            ]
        }
        rows, _ = build_ledger(payload)
        self.assertEqual(rows[0]["file_locations"], "")

    def test_policy_ignore_is_never_written_as_resolved(self):
        payload = {
            "data": [
                {
                    "id": "record-1",
                    "type": "pypi",
                    "name": "demo",
                    "version": "1.0",
                    "alerts": [alert("ignored")],
                }
            ]
        }
        rows, summary = build_ledger(payload)
        self.assertEqual(rows[0]["policy_action"], "ignore")
        self.assertEqual(rows[0]["review_status"], "OPEN")
        self.assertTrue(summary["all_ids_policy_ignored"])
        self.assertTrue(summary["all_rows_open"])

    def test_preserves_distinct_props_variants_for_one_stable_key(self):
        payload = {
            "data": [
                {
                    "id": "record-1",
                    "type": "pypi",
                    "name": "requests",
                    "version": "2.34.2",
                    "alerts": [alert("same", props={})],
                },
                {
                    "id": "record-2",
                    "type": "pypi",
                    "name": "requests",
                    "version": "2.34.2",
                    "alerts": [alert("same", file="requests/utils.py", start=2419, end=2432, props={"envVars": ""})],
                },
            ]
        }
        rows, summary = build_ledger(payload)
        self.assertEqual(rows[0]["props_json"], "{}")
        self.assertEqual(rows[0]["props_variants_json"], '[{},{"envVars":""}]')
        self.assertEqual(rows[0]["file_locations"], "requests/utils.py:2419-2432")
        self.assertEqual(summary["alert_keys_with_multiple_props_variants"], 1)

    def test_prefers_more_informative_props_but_preserves_all_variants(self):
        payload = {
            "data": [
                {
                    "id": "record-1",
                    "type": "pypi",
                    "name": "demo",
                    "version": "1.0",
                    "alerts": [alert("same", props={"notes": ""})],
                },
                {
                    "id": "record-2",
                    "type": "pypi",
                    "name": "demo",
                    "version": "1.0",
                    "alerts": [alert("same", props={"notes": "source evidence"})],
                },
            ]
        }
        rows, _ = build_ledger(payload)
        self.assertEqual(rows[0]["props_json"], '{"notes":"source evidence"}')
        self.assertEqual(
            rows[0]["props_variants_json"],
            '[{"notes":""},{"notes":"source evidence"}]',
        )

    def test_rejects_inconsistent_metadata_for_a_stable_alert_key(self):
        payload = {
            "data": [
                {
                    "id": "record-1",
                    "type": "pypi",
                    "name": "demo",
                    "version": "1.0",
                    "alerts": [alert("duplicate", file="a.py")],
                },
                {
                    "id": "record-2",
                    "type": "pypi",
                    "name": "demo",
                    "version": "1.0",
                    "alerts": [dict(alert("duplicate", file="b.py"), severity="middle")],
                },
            ]
        }
        with self.assertRaisesRegex(ValueError, "inconsistent package or alert metadata"):
            build_ledger(payload)

    def test_rejects_alerts_without_stable_keys_instead_of_dropping_them(self):
        payload = {
            "data": [
                {
                    "id": "record-1",
                    "type": "pypi",
                    "name": "demo",
                    "version": "1.0",
                    "alerts": [alert("")],
                }
            ]
        }
        with self.assertRaisesRegex(ValueError, "missing its stable alert key"):
            build_ledger(payload)

    def test_cli_writes_register_and_summary_files(self):
        payload = {
            "data": [
                {
                    "id": "record-1",
                    "type": "pypi",
                    "name": "demo",
                    "version": "1.0",
                    "manifestFiles": [{"file": "requirements.lock"}],
                    "alerts": [alert("cli-key", file="demo.py", start=10, end=15)],
                }
            ]
        }
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            source = root / "scan.json"
            output = root / "register.csv"
            summary = root / "summary.json"
            source.write_text(json.dumps(payload), encoding="utf-8")
            stdout = io.StringIO()
            argv = [
                "socket_export_ledger.py",
                str(source),
                str(output),
                "--summary",
                str(summary),
            ]
            with mock.patch.object(sys, "argv", argv), contextlib.redirect_stdout(stdout):
                self.assertEqual(main(), 0)
            with output.open(encoding="utf-8", newline="") as handle:
                rows = list(csv.DictReader(handle))
            self.assertEqual(len(rows), 1)
            self.assertEqual(rows[0]["alert_key"], "cli-key")
            self.assertEqual(rows[0]["file_locations"], "demo.py:10-15")
            self.assertEqual(json.loads(summary.read_text(encoding="utf-8"))["unique_alert_keys"], 1)
            self.assertIn('"unique_alert_keys": 1', stdout.getvalue())

    def test_rejects_payload_without_data_array(self):
        with self.assertRaises(ValueError):
            build_ledger({"results": []})


if __name__ == "__main__":
    unittest.main()
