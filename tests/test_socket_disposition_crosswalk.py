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
GPT_ANOMALY_CROSSWALK = ROOT / "docs/project/socket-gpt-anomaly-dispositions-2026-12-01.csv"


class SocketPotentialDispositionCrosswalkTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with REGISTER.open(encoding="utf-8", newline="") as handle:
            cls.register = {row["alert_key"]: row for row in csv.DictReader(handle)}
        with CROSSWALK.open(encoding="utf-8", newline="") as handle:
            cls.dispositions = list(csv.DictReader(handle))
        with GPT_SECURITY_CROSSWALK.open(encoding="utf-8", newline="") as handle:
            cls.gpt_security = list(csv.DictReader(handle))
        with GPT_ANOMALY_CROSSWALK.open(encoding="utf-8", newline="") as handle:
            cls.gpt_anomaly = list(csv.DictReader(handle))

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

    def test_every_current_gpt_anomaly_key_has_one_individual_source_review(self):
        current = {
            key: row for key, row in self.register.items()
            if row["alert_type"] == "gptAnomaly"
        }
        keys = [row["alert_key"] for row in self.gpt_anomaly]
        self.assertEqual(len(keys), 288)
        self.assertEqual(len(set(keys)), 288)
        self.assertEqual(set(keys), set(current))

    def test_gpt_anomaly_package_counts_and_evidence_fingerprints_are_exact(self):
        expected_packages = {
            "cffi": 104, "numpy": 71, "pywin32": 35, "cryptography": 19,
            "litellm": 16, "huggingface-hub": 8, "mcp": 4, "fastapi": 3,
            "orjson": 3, "pygments": 3, "anyio": 2, "botocore": 2,
            "fsspec": 2, "hf-xet": 2, "jinja2": 2, "prompt-toolkit": 2,
            "pyyaml": 2, "backports-zstd": 1, "pynacl": 1, "sniffio": 1,
            "soundfile": 1, "tiktoken": 1, "typing-inspection": 1,
            "uvloop": 1, "yaml": 1,
        }
        self.assertEqual(Counter(row["package"] for row in self.gpt_anomaly), expected_packages)
        self.assertEqual(len({row["evidence_fingerprint_sha256"] for row in self.gpt_anomaly}), 82)

    def test_every_gpt_anomaly_source_path_and_artifact_provenance_is_recorded(self):
        for row in self.gpt_anomaly:
            self.assertEqual(row["source_path_verification"], "verified_exact_path_in_versioned_artifact_member")
            source_ref = row["source_path_match"]
            self.assertTrue(source_ref.strip())
            self.assertIn("!/", source_ref)
            self.assertNotIn("/tmp/", source_ref)
            self.assertNotIn("/home/", source_ref)
            member = source_ref.split("!/", 2)[-1]
            locations = [item.strip().replace("\\", "/") for item in row["file_locations"].split(";") if item.strip()]
            self.assertTrue(any(member == item or member.endswith("/" + item) for item in locations), row["alert_key"])
            self.assertTrue(row["source_archive_or_artifact"].strip())
            self.assertTrue(row["source_artifact_sha256_or_integrity"].strip())
            self.assertTrue(row["source_behavior_group"].strip())
            self.assertTrue(row["source_behavior"].strip())

    def test_gpt_anomaly_rows_preserve_all_raw_metadata_and_scanner_risk(self):
        fields = (
            "ecosystem", "package", "version", "alert_type", "category", "severity",
            "policy_action", "policy_source", "occurrences", "package_record_id_count",
            "manifest_files", "file_locations",
        )
        for row in self.gpt_anomaly:
            source = self.register[row["alert_key"]]
            for field in fields:
                target = "socket_severity" if field == "severity" else field
                self.assertEqual(row[target], source[field], (row["alert_key"], field))
            props = __import__("json").loads(source["props_json"] or "{}")
            self.assertEqual(row["scanner_note"], props.get("notes") or props.get("note") or "")
            self.assertEqual(row["props_risk"], props.get("risk", ""))
            self.assertEqual(row["props_confidence"], str(props.get("confidence", "")))
            self.assertEqual(row["review_status_preserved"], "OPEN")
            self.assertEqual(source["review_status"], "OPEN")
            self.assertNotIn("false_positive", row["disposition"])
            self.assertNotIn("resolved", row["disposition"])

    def test_gpt_anomaly_keeps_socket_severity_distinct_from_embedded_risk(self):
        self.assertEqual(Counter((row["socket_severity"], row["props_risk"]) for row in self.gpt_anomaly), {("low", "medium"): 288})

    def test_gpt_anomaly_critical_gateway_paths_have_explicit_controls(self):
        expected = {
            "LITELLM_ATHINA_PROMPT_RESPONSE_TELEMETRY": (4, "blocked_by_shadow_external_integration_guard"),
            "LITELLM_SUPABASE_PROMPT_RESPONSE_TELEMETRY": (4, "blocked_by_shadow_external_integration_guard"),
            "LITELLM_ADMIN_UI_PDF_HTML_INJECTION": (4, "blocked_by_private_empty_litellm_ui_mount"),
            "LITELLM_GIGACHAT_IMAGE_FETCH_TLS": (3, "blocked_by_shadow_provider_guard"),
            "LITELLM_ACCESS_GROUP_EMPTY_INTERSECTION_FAIL_OPEN": (1, "blocked_by_shadow_local_only_authorization_guard"),
            "BOTOCORE_ENV_CONFIGURED_PLUGIN_IMPORT": (2, "blocked_by_shadow_child_environment_sanitization"),
            "HF_XET_NATIVE_CHUNK_HEADER_PARSE": (1, "disabled_for_gateway_by_HF_HUB_DISABLE_XET"),
        }
        for group, (count, disposition) in expected.items():
            matches = [row for row in self.gpt_anomaly if row["source_behavior_group"] == group]
            self.assertEqual(len(matches), count, group)
            self.assertTrue(all(row["disposition"] == disposition for row in matches), group)
            if group == "BOTOCORE_ENV_CONFIGURED_PLUGIN_IMPORT":
                self.assertTrue(all("YAML" in row["gateway_reachability"] for row in matches))
                self.assertTrue(all("YAML" in row["supported_path_control"] for row in matches))

    def test_gpt_anomaly_exposes_upstream_cli_path_traversal_as_residual_risk(self):
        matches = [row for row in self.gpt_anomaly if row["source_behavior_group"] == "HF_HUB_SKILLS_INSTALL_PATH_TRAVERSAL"]
        self.assertEqual(len(matches), 2)
        for row in matches:
            self.assertEqual(row["disposition"], "upstream_cli_path_traversal_not_reachable_from_gateway")
            self.assertIn("not fixed", row["residual_risk"])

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
