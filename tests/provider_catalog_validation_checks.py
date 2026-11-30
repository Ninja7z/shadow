from __future__ import annotations

import copy
import sys
import tempfile
import unittest
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from validate_provider_catalog import CATALOG, validate_catalog  # noqa: E402


class ProviderCatalogValidationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.catalog = yaml.safe_load(CATALOG.read_text(encoding="utf-8"))

    def validate_mutation(self, mutate):
        document = copy.deepcopy(self.catalog)
        mutate(document["providers"])
        with tempfile.TemporaryDirectory(prefix="shadow-provider-catalog-") as directory:
            path = Path(directory) / "providers.yaml"
            path.write_text(yaml.safe_dump(document, sort_keys=False), encoding="utf-8")
            return validate_catalog(path)

    def test_all_catalog_routes_resolve_with_pinned_litellm(self):
        self.assertEqual(validate_catalog(CATALOG), [])

    def test_inflection_pi_variants_use_official_openai_compatible_routes(self):
        providers = {item["id"]: item for item in self.catalog["providers"]}
        stable = providers["inflection-pi"]
        preview = providers["inflection-pi-preview"]
        self.assertEqual(stable["model"], "openai/inflection_3_pi")
        self.assertEqual(preview["model"], "openai/Pi-3.1")
        for provider in (stable, preview):
            self.assertEqual(provider["api_base"], "https://api.inflection.ai/v1")
            self.assertEqual(provider["api_key_env"], "INFLECTION_API_KEY")
            self.assertFalse(provider["auto_fallback"])

    def test_inflection_paid_preview_cannot_join_auto_fallback(self):
        def enable_preview_fallback(items):
            next(item for item in items if item["id"] == "inflection-pi-preview")["auto_fallback"] = True
        errors = self.validate_mutation(enable_preview_fallback)
        self.assertTrue(any("paid/mixed provider cannot enter automatic fallback" in error for error in errors), errors)

    def test_paid_provider_cannot_be_enabled_for_automatic_fallback(self):
        errors = self.validate_mutation(lambda items: items[0].update(auto_fallback=True))
        self.assertTrue(any("paid/mixed provider" in error for error in errors), errors)

    def test_provider_priority_keeps_openai_before_anthropic(self):
        def swap(items):
            items[0], items[1] = items[1], items[0]
        errors = self.validate_mutation(swap)
        self.assertTrue(any("priority must begin" in error for error in errors), errors)

    def test_cloudflare_account_placeholder_must_be_declared(self):
        def remove_account_requirement(items):
            next(item for item in items if item["id"] == "cloudflare")["required_env"] = []
        errors = self.validate_mutation(remove_account_requirement)
        self.assertTrue(any("placeholders missing" in error for error in errors), errors)

    def test_auto_fallback_must_be_a_boolean_not_a_string(self):
        errors = self.validate_mutation(lambda items: items[0].update(auto_fallback="false"))
        self.assertTrue(any("auto_fallback must be a YAML boolean" in error for error in errors), errors)

    def test_custom_provider_endpoint_must_be_https_and_credential_free(self):
        def weaken_endpoint(items):
            next(item for item in items if item["id"] == "cloudflare")["api_base"] = "http://user:pass@example.test/path?token=secret"
        errors = self.validate_mutation(weaken_endpoint)
        self.assertTrue(any("custom api_base must be an HTTPS" in error for error in errors), errors)


if __name__ == "__main__":
    unittest.main()
