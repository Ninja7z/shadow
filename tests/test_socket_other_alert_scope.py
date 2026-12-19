"""Keep Socket behavior/capability alerts mapped to exact shipped lock scope."""
import csv
import json
import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
REGISTER = ROOT / "docs/project/socket-alert-register-2026-11-30.csv"
SEMVER_REMEDIATION = ROOT / "docs/project/socket-semver-remediation-2026-12-01.csv"
URLSTRINGS_CROSSWALK = ROOT / "docs/project/socket-urlstrings-dispositions-2026-12-01.csv"
NETWORK_ENV_CROSSWALK = ROOT / "docs/project/socket-network-env-dispositions-2026-12-01.csv"
NETWORK_SOURCE_REVIEW = ROOT / "docs/project/socket-network-source-review-2026-12-01.csv"
DID_YOU_MEAN_CROSSWALK = ROOT / "docs/project/socket-gpt-did-you-mean-dispositions-2026-12-01.csv"


# Historical Socket rows stay tied to the version that was scanned.
# The December 18 dependency remediation superseded these exact pins.
SECURITY_REFRESH = {
    ("litellm", "1.111.0"): "1.114.1",
    ("litellm-proxy", "1.111.0"): "1.114.1",
    ("orjson", "3.13.0"): None,
}


def canonical(name):
    return re.sub(r"[-_.]+", "-", name).lower()


def read_lock(path):
    result = {}
    for line in path.read_text(encoding="utf-8").splitlines():
        match = re.match(r"^([A-Za-z0-9][A-Za-z0-9_.-]*)==([^\\\s;]+)", line)
        if match:
            result[canonical(match.group(1))] = match.group(2)
    return result


class SocketOtherAlertScopeTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with REGISTER.open(encoding="utf-8", newline="") as handle:
            rows = list(csv.DictReader(handle))
        cls.rows = [row for row in rows if row["alert_type"] not in ("potentialVulnerability", "gptAnomaly", "gptSecurity") and "license" not in row["alert_type"].lower() and "license" not in row["category"].lower()]
        with SEMVER_REMEDIATION.open(encoding="utf-8", newline="") as handle:
            cls.semver_remediations = list(csv.DictReader(handle))
        with URLSTRINGS_CROSSWALK.open(encoding="utf-8", newline="") as handle:
            cls.urlstrings = list(csv.DictReader(handle))
        with NETWORK_ENV_CROSSWALK.open(encoding="utf-8", newline="") as handle:
            cls.network_env = list(csv.DictReader(handle))
        with NETWORK_SOURCE_REVIEW.open(encoding="utf-8", newline="") as handle:
            cls.network_source_review = list(csv.DictReader(handle))
        with DID_YOU_MEAN_CROSSWALK.open(encoding="utf-8", newline="") as handle:
            cls.did_you_mean = list(csv.DictReader(handle))
        cls.core = read_lock(ROOT / "requirements.lock")
        cls.audio = read_lock(ROOT / "requirements-audio.lock")
        package_lock = json.loads((ROOT / "package-lock.json").read_text(encoding="utf-8"))
        cls.npm = {path.rsplit("node_modules/", 1)[-1].lower(): metadata.get("version") for path, metadata in package_lock["packages"].items() if "node_modules/" in path and isinstance(metadata, dict)}

    def test_all_485_other_alerts_map_to_exact_locked_dependency_scope(self):
        counts = {"python-core": 0, "python-audio-only": 0, "npm": 0, "superseded-by-fixed-core-version": 0, "superseded-by-orjson-remediation": 0}
        superseded = {row["alert_key"]: row for row in self.semver_remediations}
        for row in self.rows:
            name = canonical(row["package"])
            version = row["version"]
            if self.core.get(name) == version:
                counts["python-core"] += 1
            elif self.audio.get(name) == version:
                counts["python-audio-only"] += 1
            elif self.npm.get(row["package"].lower()) == version:
                counts["npm"] += 1
            elif row["alert_key"] in superseded:
                remediated = superseded[row["alert_key"]]
                self.assertEqual((name, version), ("semver", remediated["scanned_version"]))
                self.assertEqual(self.core.get(name), remediated["current_locked_version"])
                counts["superseded-by-fixed-core-version"] += 1
            elif (name, version) in SECURITY_REFRESH:
                replacement = SECURITY_REFRESH[name, version]
                if replacement is None:
                    self.assertNotIn(name, self.core)
                    self.assertNotIn(name, self.audio)
                    self.assertEqual(self.core.get("meteorjson"), "3.13.0")
                else:
                    self.assertEqual(self.core.get(name), replacement)
                counts["superseded-by-orjson-remediation"] += 1
            else:
                self.fail(f"Unmapped Socket alert {row['alert_key']}: {row['package']}=={version}")
        self.assertEqual(len(self.rows), 485)
        self.assertEqual(counts, {"python-core": 449, "python-audio-only": 13, "npm": 5, "superseded-by-fixed-core-version": 1, "superseded-by-orjson-remediation": 17})

    def test_semver_historical_socket_signal_is_distinct_from_the_new_cve_remediation(self):
        self.assertEqual(len(self.semver_remediations), 1)
        row = self.semver_remediations[0]
        source = next(item for item in self.rows if item["alert_key"] == row["alert_key"])
        self.assertEqual((source["package"], source["version"], source["alert_type"]), ("semver", "3.1.2", "urlStrings"))
        self.assertEqual(row["raw_alert_status"], "OPEN")
        self.assertIn("not this CVE", row["dependency_audit_finding"])
        self.assertEqual(row["current_locked_version"], "3.1.3")
        self.assertEqual(self.core["semver"], "3.1.3")
        self.assertIn("CVE-2026-140095", row["dependency_audit_finding"])

    def test_high_signal_categories_record_source_path_coverage_without_closing_findings(self):
        expected = {
            "shellAccess": (51, 4),
            "usesEval": (48, 18),
            "envVars": (24, 11),
            "filesystemAccess": (87, 17),
            "networkAccess": (54, 17),
            "installScripts": (7, 7),
            "hasNativeCode": (32, 26),
        }
        for alert_type, (total, with_path) in expected.items():
            rows = [row for row in self.rows if row["alert_type"] == alert_type]
            self.assertEqual(len(rows), total, alert_type)
            self.assertEqual(sum(bool(row["file_locations"].strip()) for row in rows), with_path, alert_type)
            self.assertTrue(all(row["review_status"] == "OPEN" for row in rows), alert_type)

    def test_eval_and_filesystem_source_hits_are_pinned_without_clearing_alerts(self):
        expected = {
            "usesEval": {
                "botocore", "fastapi", "frozenlist", "gunicorn", "h11", "httpx",
                "huggingface-hub", "markdown-it-py", "packaging", "propcache",
                "pydantic", "regex", "rich", "six", "tiktoken", "tqdm",
                "websockets", "yarl",
            },
            "filesystemAccess": {
                "@clack/prompts", "aiosignal", "attrs", "fastapi", "importlib-metadata",
                "jmespath", "jsonschema-specifications", "mcp-types", "oauthlib",
                "pyyaml", "referencing", "rpds-py", "six", "typing-extensions",
                "tzdata", "uvloop", "zipp",
            },
        }
        for alert_type, packages in expected.items():
            rows = [row for row in self.rows if row["alert_type"] == alert_type and row["file_locations"].strip()]
            self.assertEqual({row["package"] for row in rows}, packages, alert_type)
            self.assertTrue(all(row["review_status"] == "OPEN" for row in rows), alert_type)

    def test_network_and_environment_source_hits_are_pinned_and_open(self):
        expected = {
            "networkAccess": {
                "backports-zstd", "boto3", "cryptography", "fastapi", "filelock",
                "granian", "idna", "markdown-it-py", "mcp", "multidict",
                "opentelemetry-api", "orjson", "prompt-toolkit", "pydantic",
                "tiktoken", "tzlocal", "wcwidth",
            },
            "envVars": {
                "@clack/core", "@clack/prompts", "aiohttp", "dnspython", "fastapi",
                "filelock", "granian", "requests", "rpds-py", "tzlocal", "urllib3",
            },
        }
        for alert_type, packages in expected.items():
            rows = [row for row in self.rows if row["alert_type"] == alert_type and row["file_locations"].strip()]
            self.assertEqual({row["package"] for row in rows}, packages, alert_type)
            self.assertTrue(all(row["review_status"] == "OPEN" for row in rows), alert_type)
        url_rows = [row for row in self.rows if row["alert_type"] == "urlStrings"]
        self.assertEqual(len(url_rows), 177)
        self.assertTrue(all(row["review_status"] == "OPEN" for row in url_rows))

    def test_urlstrings_crosswalk_maps_every_key_without_inferring_network_execution(self):
        source = {row["alert_key"]: row for row in self.rows if row["alert_type"] == "urlStrings"}
        mapped = {row["alert_key"]: row for row in self.urlstrings}
        self.assertEqual(len(source), 177)
        self.assertEqual(len(mapped), 177)
        self.assertEqual(set(mapped), set(source))
        self.assertEqual(sum(int(row["url_value_count"]) for row in self.urlstrings), 8829)
        scheme_totals = {"https": 0, "http": 0, "ftp": 0}
        for row in self.urlstrings:
            for item in row["scheme_counts"].split("; "):
                scheme, separator, value = item.partition("=")
                if separator and scheme in scheme_totals:
                    scheme_totals[scheme] += int(value)
        self.assertEqual(scheme_totals, {"https": 7681, "http": 1134, "ftp": 14})
        for key, row in mapped.items():
            self.assertEqual(row["source_location_status"], "no_file_locations_in_socket_export")
            self.assertEqual(row["raw_alert_status"], "OPEN")
            self.assertEqual(source[key]["review_status"], "OPEN")
            self.assertEqual(row["disposition"], "url_strings_present; source context unavailable; no runtime network conclusion")
            self.assertTrue(row["url_values_sha256"].strip())
            self.assertTrue(row["next_evidence_action"].strip())

    def test_network_and_environment_indicators_have_exact_key_crosswalks(self):
        source = {row["alert_key"]: row for row in self.rows if row["alert_type"] in {"networkAccess", "envVars"}}
        mapped = {row["alert_key"]: row for row in self.network_env}
        self.assertEqual(len(source), 78)
        self.assertEqual(len(mapped), 78)
        self.assertEqual(set(mapped), set(source))
        for alert_type, total, with_paths in (("networkAccess", 54, 17), ("envVars", 24, 11)):
            group = [row for row in self.network_env if row["alert_type"] == alert_type]
            self.assertEqual(len(group), total)
            self.assertEqual(sum(bool(row["file_locations"].strip()) for row in group), with_paths)
            self.assertTrue(all(row["raw_alert_status"] == "OPEN" for row in group))
            self.assertTrue(all(row["source_review_status"] == "not_source_reviewed_from_export_alone" for row in group))
            self.assertTrue(all(row["disposition"] == "capability_indicator_only; no runtime or exfiltration conclusion" for row in group))
        self.assertEqual({row["explicit_env_var_names"] for row in self.network_env if row["explicit_env_var_names"]}, {"ACCESSIBLE", "CI"})

    def test_all_17_network_source_locations_have_cautious_versioned_source_notes(self):
        source = {row["alert_key"]: row for row in self.rows if row["alert_type"] == "networkAccess" and row["file_locations"].strip()}
        mapped = {row["alert_key"]: row for row in self.network_source_review}
        self.assertEqual(len(source), 17)
        self.assertEqual(len(mapped), 17)
        self.assertEqual(set(mapped), set(source))
        self.assertEqual({row["package"] for row in self.network_source_review}, {
            "backports-zstd", "boto3", "cryptography", "fastapi", "filelock", "granian", "idna",
            "markdown-it-py", "mcp", "multidict", "opentelemetry-api", "orjson", "prompt-toolkit",
            "pydantic", "tiktoken", "tzlocal", "wcwidth",
        })
        for key, row in mapped.items():
            self.assertEqual(row["file_locations"], source[key]["file_locations"])
            self.assertEqual(row["raw_alert_status"], "OPEN")
            self.assertEqual(row["disposition"], "preliminary_source_context_only; raw finding remains open")
            self.assertTrue(row["residual_or_evidence_gap"].strip())
            self.assertTrue(row["upstream_observation"].strip())
        self.assertEqual(sum(row["source_check_level"] == "line_range_mismatch" for row in mapped.values()), 5)

    def test_all_five_gpt_did_you_mean_keys_map_to_exact_parent_dependencies(self):
        source = {row["alert_key"]: row for row in self.rows if row["alert_type"] == "gptDidYouMean"}
        mapped = {row["alert_key"]: row for row in self.did_you_mean}
        self.assertEqual(len(source), 5)
        self.assertEqual(set(mapped), set(source))
        self.assertEqual(len([row for row in self.did_you_mean if row["package"] == "httpcore2"]), 2)
        self.assertEqual({row["package"] for row in self.did_you_mean}, {"fast-string-width", "fast-wrap-ansi", "httpcore2", "httpx2-jsfetch"})
        for key, row in mapped.items():
            self.assertEqual(row["raw_alert_status"], "OPEN")
            self.assertEqual(row["review_status"], "OPEN")
            self.assertEqual(source[key]["version"], row["version"])
            self.assertEqual(source[key]["package"], row["package"])
            self.assertTrue("similarity signal remains open" in row["disposition"])
            self.assertTrue(row["dependency_path"].strip())
            self.assertTrue(row["evidence_gap"].strip())
        jsfetch = next(row for row in self.did_you_mean if row["package"] == "httpx2-jsfetch")
        self.assertIn("sys_platform == emscripten", jsfetch["dependency_path"])
        self.assertIn("not installed on supported Linux, macOS or Windows", jsfetch["pinned_parent_evidence"])
        for row in self.did_you_mean:
            if row["package"] in {"fast-string-width", "fast-wrap-ansi"}:
                self.assertIn("@clack/prompts@1.9.0", row["dependency_path"])
                self.assertIn("@clack/core@1.6.0", row["dependency_path"])

    def test_shell_access_locations_are_explicitly_preserved_for_review(self):
        rows = [row for row in self.rows if row["alert_type"] == "shellAccess"]
        expected = {
            "orjson": "orjson-3.13.0/include/yyjson/yyjson.h",
            "pycparser": "pycparser/__init__.py:382-417",
            "python-dateutil": "dateutil/zoneinfo/rebuild.py:67-114",
            "soundfile": "soundfile-0.14.0/doc/conf.py:473-508",
        }
        self.assertEqual(len(rows), 51)
        self.assertEqual(len([row for row in rows if row["file_locations"].strip()]), 4)
        for row in rows:
            if row["file_locations"].strip():
                self.assertIn(row["package"], expected)
                self.assertIn(expected[row["package"]], row["file_locations"])
                self.assertEqual(row["review_status"], "OPEN")

    def test_install_script_alerts_are_rust_build_hooks_and_stay_open(self):
        rows = [row for row in self.rows if row["alert_type"] == "installScripts"]
        disposition_path = ROOT / "docs/project/socket-install-script-dispositions-2026-12-01.csv"
        with disposition_path.open(encoding="utf-8", newline="") as handle:
            dispositions = list(csv.DictReader(handle))
        self.assertEqual({row["alert_key"] for row in dispositions}, {row["alert_key"] for row in rows})
        self.assertTrue(all(row["review_status"] == "OPEN" for row in dispositions))
        self.assertTrue(all(row["disposition"] == "mitigated_for_supported_wheel_only_install; source_build_hooks_remain" for row in dispositions))
        installer = (ROOT / "scripts/shadow.py").read_text(encoding="utf-8")
        self.assertIn('"--require-hashes"', installer)
        self.assertIn('"--only-binary=:all:"', installer)
        expected = {
            "cryptography": "cryptography-50.0.2/src/rust/build.rs",
            "granian": "granian-2.8.9/build.rs",
            "jiter": "jiter-0.19.0/crates/jiter/build.rs",
            "litellm": "litellm-1.111.0/litellm/rust/crates/python-bridge/build.rs",
            "orjson": "orjson-3.13.0/build.rs",
            "pydantic-core": "pydantic_core-2.50.5/build.rs",
            "rpds-py": "rpds_py-2026.9.1/build.rs",
        }
        self.assertEqual(len(rows), 7)
        for row in rows:
            self.assertIn(row["package"], expected)
            self.assertIn(expected[row["package"]], row["file_locations"])
            self.assertEqual(row["review_status"], "OPEN")

    def test_scope_classification_does_not_mark_alerts_resolved(self):
        for row in self.rows:
            self.assertEqual(row["review_status"], "OPEN")
            self.assertEqual(row["policy_action"], "ignore")


if __name__ == "__main__":
    unittest.main()
