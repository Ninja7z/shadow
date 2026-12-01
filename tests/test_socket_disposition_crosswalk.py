"""Keep current Socket potential-vulnerability evidence mapped to stable IDs."""
from __future__ import annotations

import csv
import unittest
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
REGISTER = ROOT / "docs/project/socket-alert-register-2026-11-30.csv"
CROSSWALK = ROOT / "docs/project/socket-potential-vulnerability-dispositions-2026-11-30.csv"
GPT_SECURITY_CROSSWALK = ROOT / "docs/project/socket-gpt-security-dispositions-2026-11-30.csv"


class SocketPotentialDispositionCrosswalkTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with REGISTER.open(encoding="utf-8", newline="") as handle:
            cls.register = {row["alert_key"]: row for row in csv.DictReader(handle)}
        with CROSSWALK.open(encoding="utf-8", newline="") as handle:
            cls.dispositions = list(csv.DictReader(handle))
        with GPT_SECURITY_CROSSWALK.open(encoding="utf-8", newline="") as handle:
            cls.gpt_security = list(csv.DictReader(handle))

    def test_every_current_potential_vulnerability_key_has_one_crosswalk_row(self):
        current_keys = {
            key for key, row in self.register.items()
            if row["alert_type"] == "potentialVulnerability"
        }
        mapped_keys = [row["alert_key"] for row in self.dispositions]
        self.assertEqual(len(mapped_keys), 47)
        self.assertEqual(len(set(mapped_keys)), 47)
        self.assertEqual(set(mapped_keys), current_keys)

    def test_crosswalk_groups_match_exact_package_version_and_source_location(self):
        expected = {
            "NUMPY_F2PY_EVAL": ("numpy", "2.5.5", "capi_maps.py", 29),
            "NUMPY_MESON_PICKLE": ("numpy", "2.5.5", "regen_checker.py", 1),
            "PYYAML_UNSAFE_CONSTRUCTORS": ("pyyaml", "6.0.4", "yaml/constructor.py", 17),
        }
        counts = Counter(row["evidence_group"] for row in self.dispositions)
        self.assertEqual(counts, {key: value[3] for key, value in expected.items()})
        for disposition in self.dispositions:
            source = self.register[disposition["alert_key"]]
            package, version, path, _ = expected[disposition["evidence_group"]]
            self.assertEqual(source["package"], package)
            self.assertEqual(source["version"], version)
            self.assertIn(path, source["file_locations"])
            self.assertEqual(disposition["file_locations"], source["file_locations"])
            self.assertEqual(source["review_status"], "OPEN")

    def test_every_current_gpt_security_key_has_one_source_crosswalk(self):
        current_keys = {
            key for key, row in self.register.items()
            if row["alert_type"] == "gptSecurity"
        }
        mapped_keys = [row["alert_key"] for row in self.gpt_security]
        self.assertEqual(len(mapped_keys), 34)
        self.assertEqual(len(set(mapped_keys)), 34)
        self.assertEqual(set(mapped_keys), current_keys)

    def test_gpt_security_groups_and_source_metadata_match_the_current_register(self):
        from collections import Counter
        expected = {
            "APSCHEDULER_IMPORT_JOBS": 2,
            "FASTAPI_DOCS_PASSWORD_ECHO": 1,
            "GUNICORN_EXAMPLE_EXEC": 1,
            "LITELLM_CUSTOM_AUTH": 3,
            "MCP_RESOURCE_HELPERS": 2,
            "NUMPY_F2PY_EVAL": 14,
            "NUMPY_MATHJAX_DYNAMIC_LOADER": 1,
            "NUMPY_SORT_BENCH_SHELL": 1,
            "NUMPY_MESON_LOADER_PICKLE": 1,
            "NUMPY_MESON_CLEANTREES_PICKLE": 1,
            "NUMPY_MESON_VCSTAGGER": 1,
            "ORJSON_DATACLASS_FALLBACK": 1,
            "PYGMENTS_FORMATTER_EXEC": 2,
            "PYTHON_MULTIPART_LEGACY_SHIM": 2,
            "PYYAML_EXAMPLE_FULL_LOAD": 1,
        }
        self.assertEqual(Counter(row["evidence_group"] for row in self.gpt_security), expected)
        for row in self.gpt_security:
            source = self.register[row["alert_key"]]
            for field in ("ecosystem", "package", "version", "alert_type", "severity", "file_locations"):
                self.assertEqual(row[field], source[field], (row["alert_key"], field))

    def test_gpt_security_custom_auth_finding_is_blocked_before_launch(self):
        matches = [row for row in self.gpt_security if row["evidence_group"] == "LITELLM_CUSTOM_AUTH"]
        self.assertEqual(len(matches), 3)
        for row in matches:
            self.assertEqual(row["disposition"], "blocked_by_shadow_validate_and_start_before_litellm_launch")
            self.assertIn("general_settings.custom_auth", row["supported_path_control"])
            self.assertEqual(self.register[row["alert_key"]]["review_status"], "OPEN")

    def test_gpt_security_sidecar_does_not_convert_source_review_to_resolution(self):
        for row in self.gpt_security:
            self.assertEqual(row["evidence_review_status"], "source_reviewed")
            self.assertTrue(row["verification_evidence"].strip())
            self.assertEqual(self.register[row["alert_key"]]["review_status"], "OPEN")
            self.assertNotIn("false_positive", row["disposition"])
            self.assertNotIn("resolved", row["disposition"])

    def test_review_records_document_mitigations_without_closing_raw_alerts(self):
        for row in self.dispositions:
            self.assertEqual(row["evidence_review_status"], "evidence_reviewed")
            self.assertTrue(row["verification_evidence"].strip())
            self.assertTrue(row["gateway_reachability"].strip())
            self.assertTrue(row["supported_path_control"].strip())
            self.assertNotIn("false_positive", row["disposition"])
            self.assertNotIn("resolved", row["disposition"])
            self.assertEqual(self.register[row["alert_key"]]["review_status"], "OPEN")


if __name__ == "__main__":
    unittest.main()
