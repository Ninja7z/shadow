from __future__ import annotations

import json
from pathlib import Path
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from validate_third_party_notices import validate_notice_coverage


PROJECT_ROOT = Path(__file__).resolve().parents[1]


class ThirdPartyNoticeCoverageTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temp = tempfile.TemporaryDirectory(prefix="shadow-third-party-notices-")
        self.root = Path(self.temp.name)
        (self.root / "scripts").mkdir()
        (self.root / "tests").mkdir()
        (self.root / "requirements.lock").write_text(
            "alpha_pkg==1.0.0 \\\n    --hash=sha256:abc\nbeta-pkg==2.0.0 \\\n    --hash=sha256:def\n",
            encoding="utf-8",
        )
        (self.root / "requirements-audio.lock").write_text(
            "alpha-pkg==1.0.0 \\\nbeta_pkg==2.0.0 \\\nsoundfile==0.14.0 \\\nnumpy==2.0.0\n",
            encoding="utf-8",
        )
        package_lock = {
            "name": "shadow-gateway",
            "lockfileVersion": 3,
            "packages": {
                "": {"name": "shadow-gateway", "version": "1.0.0"},
                "node_modules/@scope/tool": {"version": "3.0.0"},
                "node_modules/yaml": {"version": "2.0.0"},
            },
        }
        (self.root / "package-lock.json").write_text(json.dumps(package_lock), encoding="utf-8")
        (self.root / "THIRD_PARTY_NOTICES.md").write_text(
            """# Notices

## Python runtime packages
| Distribution | Locked version | Reported license / evidence | Upstream |
|---|---:|---|---|
| Alpha_Pkg | 1.0.0 | MIT | PyPI |
| beta-pkg | 2.0.0 | Apache-2.0 | PyPI |

## Optional audio dependency inventory
| Additional audio distribution | Locked version | Reported license / evidence | Upstream |
|---|---:|---|---|
| soundfile | 0.14.0 | BSD-3-Clause + LGPL components | PyPI |
| numpy | 2.0.0 | BSD-3-Clause | PyPI |

## Optional component requiring additional attention
Text.

## JavaScript / npm dependency packages
| Package | Locked version | License metadata |
|---|---:|---|
| @scope/tool | 3.0.0 | MIT |
| yaml | 2.0.0 | ISC |

## Distribution checklist
Text.
""",
            encoding="utf-8",
        )

    def tearDown(self) -> None:
        self.temp.cleanup()

    def test_exact_core_audio_and_npm_inventory_passes(self) -> None:
        self.assertEqual(validate_notice_coverage(self.root), [])

    def test_missing_and_stale_versions_are_reported(self) -> None:
        notices = self.root / "THIRD_PARTY_NOTICES.md"
        content = notices.read_text(encoding="utf-8")
        content = content.replace("| beta-pkg | 2.0.0 | Apache-2.0 | PyPI |", "| beta-pkg | 1.9.0 | Apache-2.0 | PyPI |")
        content = content.replace("| yaml | 2.0.0 | ISC |", "| yaml | 1.9.0 | ISC |")
        notices.write_text(content, encoding="utf-8")
        errors = validate_notice_coverage(self.root)
        self.assertTrue(any("beta-pkg==2.0.0" in error for error in errors))
        self.assertTrue(any("yaml==2.0.0" in error for error in errors))

    def test_shared_audio_dependencies_must_match_core_versions(self) -> None:
        audio = self.root / "requirements-audio.lock"
        audio.write_text(
            audio.read_text(encoding="utf-8").replace("alpha-pkg==1.0.0", "alpha-pkg==1.1.0"),
            encoding="utf-8",
        )
        errors = validate_notice_coverage(self.root)
        self.assertTrue(any("audio lock: alpha-pkg version 1.1.0 differs from core 1.0.0" in error for error in errors))

    def test_semver_security_fix_is_pinned_in_all_dependency_metadata(self) -> None:
        core = (PROJECT_ROOT / "requirements.lock").read_text(encoding="utf-8")
        constraints = (PROJECT_ROOT / "requirements.constraints.txt").read_text(encoding="utf-8")
        requirements = (PROJECT_ROOT / "requirements.txt").read_text(encoding="utf-8")
        notices = (PROJECT_ROOT / "THIRD_PARTY_NOTICES.md").read_text(encoding="utf-8")
        self.assertIn("semver==3.1.3", core)
        self.assertIn("semver==3.1.3", constraints)
        self.assertIn("semver<4,>=3.1.3", requirements)
        self.assertIn("| semver | 3.1.3 |", notices)

    def test_empty_core_lock_is_rejected(self) -> None:
        (self.root / "requirements.lock").write_text("# no pinned packages\n", encoding="utf-8")
        errors = validate_notice_coverage(self.root)
        self.assertTrue(any("core lock contains no pinned distributions" in error for error in errors))

    def test_missing_license_evidence_is_rejected(self) -> None:
        notices = self.root / "THIRD_PARTY_NOTICES.md"
        content = notices.read_text(encoding="utf-8").replace(
            "| Alpha_Pkg | 1.0.0 | MIT | PyPI |",
            "| Alpha_Pkg | 1.0.0 | | PyPI |",
        )
        notices.write_text(content, encoding="utf-8")
        errors = validate_notice_coverage(self.root)
        self.assertTrue(any("needs both a version and license evidence" in error for error in errors))


if __name__ == "__main__":
    unittest.main(verbosity=2)
