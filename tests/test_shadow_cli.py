from __future__ import annotations

import contextlib
import importlib.util
import io
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

import yaml
from unittest.mock import patch

MODULE = Path(__file__).resolve().parents[1] / "scripts" / "shadow.py"
SPEC = importlib.util.spec_from_file_location("shadow_cli", MODULE)
assert SPEC and SPEC.loader
shadow = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(shadow)


def assert_private_env_file(test_case, path: Path):
    if os.name == "nt":
        result = subprocess.run(["icacls", str(path)], text=True, capture_output=True, check=True)
        test_case.assertNotRegex(
            result.stdout,
            r"(?i)(?:Everyone|Authenticated Users|BUILTIN\\Users|\\Users):",
            "The private .env file must not grant access to broad user groups.",
        )
    else:
        test_case.assertEqual(path.stat().st_mode & 0o777, 0o600)


class GeneratedConfigTests(unittest.TestCase):
    @unittest.skipIf(os.name == "nt", "Symlink creation may require Windows Developer Mode or elevation.")
    def test_read_env_refuses_a_symlink_without_reading_outside_the_install(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory) / "install"
            root.mkdir()
            external = Path(directory) / "outside.env"
            external.write_text("LITELLM_MASTER_KEY=external-secret\\n", encoding="utf-8")
            env_path = root / ".env"
            env_path.symlink_to(external)
            with patch.object(shadow, "ROOT", root), patch.object(shadow, "ENV_FILE", env_path):
                with self.assertRaisesRegex(ValueError, "symbolic link"):
                    shadow.read_env()
            self.assertEqual(external.read_text(encoding="utf-8"), "LITELLM_MASTER_KEY=external-secret\\n")

    @unittest.skipIf(os.name == "nt", "Symlink creation may require Windows Developer Mode or elevation.")
    def test_write_env_refuses_a_symlink_without_overwriting_outside_data(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory) / "install"
            root.mkdir()
            external = Path(directory) / "outside.env"
            external.write_text("KEEP=external\\n", encoding="utf-8")
            env_path = root / ".env"
            env_path.symlink_to(external)
            with patch.object(shadow, "ROOT", root), patch.object(shadow, "ENV_FILE", env_path):
                with self.assertRaisesRegex(ValueError, "symbolic link"):
                    shadow.write_env({"LITELLM_MASTER_KEY": "replacement-secret"})
            self.assertEqual(external.read_text(encoding="utf-8"), "KEEP=external\\n")

    @unittest.skipIf(os.name == "nt", "POSIX hard-link permissions differ from Windows ACLs.")
    def test_private_env_refuses_hard_links_to_external_credentials(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory) / "install"
            root.mkdir()
            external = Path(directory) / "outside.env"
            external.write_text("LITELLM_MASTER_KEY=linked-secret\\n", encoding="utf-8")
            env_path = root / ".env"
            os.link(external, env_path)
            with patch.object(shadow, "ROOT", root), patch.object(shadow, "ENV_FILE", env_path):
                with self.assertRaisesRegex(ValueError, "single link"):
                    shadow.read_env()
                with self.assertRaisesRegex(ValueError, "multiple hard links"):
                    shadow.write_env({"LITELLM_MASTER_KEY": "replacement"})
            self.assertEqual(external.read_text(encoding="utf-8"), "LITELLM_MASTER_KEY=linked-secret\\n")

    @unittest.skipIf(os.name == "nt", "Symlink creation may require Windows Developer Mode or elevation.")
    def test_private_env_refuses_a_symlinked_parent_directory(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory) / "install"
            outside = Path(directory) / "outside"
            root.mkdir()
            outside.mkdir()
            (outside / "credentials.env").write_text("KEEP=external\\n", encoding="utf-8")
            (root / "config").symlink_to(outside, target_is_directory=True)
            env_path = root / "config" / "credentials.env"
            with patch.object(shadow, "ROOT", root), patch.object(shadow, "ENV_FILE", env_path):
                with self.assertRaisesRegex(ValueError, "symbolic link"):
                    shadow.read_env()

    @unittest.skipIf(os.name == "nt", "Symlink creation may require Windows Developer Mode or elevation.")
    def test_load_yaml_refuses_a_symlinked_local_provider_file(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory) / "install"
            (root / "config").mkdir(parents=True)
            outside = Path(directory) / "outside.yaml"
            outside.write_text("providers: []\\n", encoding="utf-8")
            local = root / "config" / "providers.local.yaml"
            local.symlink_to(outside)
            with patch.object(shadow, "ROOT", root):
                with self.assertRaisesRegex(ValueError, "symbolic link"):
                    shadow.load_yaml(local, {"providers": []})
            self.assertEqual(outside.read_text(encoding="utf-8"), "providers: []\\n")

    def test_load_yaml_rejects_python_object_apply_tags(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            config_dir = root / "config"
            config_dir.mkdir()
            config_path = config_dir / "shadow.yaml"
            config_path.write_text(
                "!!python/object/apply:os.system ['echo SOCKET_YAML_TAG_EXECUTED']\n",
                encoding="utf-8",
            )
            with patch.object(shadow, "ROOT", root):
                with self.assertRaises(yaml.constructor.ConstructorError):
                    shadow.load_yaml(config_path, {})

    def test_env_writer_round_trips_values_portably(self):
        with tempfile.TemporaryDirectory() as directory:
            env_path = Path(directory) / ".env"
            secret = "token with spaces $HOME 'quoted' # value"
            with patch.object(shadow, "ROOT", env_path.parent), patch.object(shadow, "ENV_FILE", env_path):
                shadow.write_env({"LITELLM_MASTER_KEY": "local-test-key", "CUSTOM_API_KEY": secret})
                self.assertEqual(shadow.read_env()["CUSTOM_API_KEY"], secret)

    @unittest.skipIf(os.name == "nt", "Bash is not a Windows runtime dependency; dotenv round-trip is tested portably below.")
    def test_env_writer_round_trips_shell_sensitive_values(self):
        with tempfile.TemporaryDirectory() as directory:
            env_path = Path(directory) / ".env"
            secret = "token with spaces $HOME 'quoted' # value"
            with patch.object(shadow, "ROOT", env_path.parent), patch.object(shadow, "ENV_FILE", env_path):
                shadow.write_env({"LITELLM_MASTER_KEY": "local-test-key", "CUSTOM_API_KEY": secret})
                self.assertEqual(shadow.read_env()["CUSTOM_API_KEY"], secret)
            import subprocess
            sourced = subprocess.run(["bash", "-c", 'set -a; source "$1"; printf %s "$CUSTOM_API_KEY"', "shadow-env-test", str(env_path)], text=True, capture_output=True, check=True)
            self.assertEqual(sourced.stdout, secret)
            assert_private_env_file(self, env_path)

    def test_provider_catalog_prioritizes_openai_then_anthropic(self):
        catalog = shadow.load_yaml(shadow.CATALOG, {"providers": []})
        provider_ids = [item["id"] for item in catalog["providers"]]
        self.assertEqual(provider_ids[:2], ["openai", "anthropic"])
        self.assertEqual(provider_ids.count("openai"), 1)
        self.assertEqual(provider_ids.count("anthropic"), 1)
        self.assertFalse(next(item for item in catalog["providers"] if item["id"] == "openai")["auto_fallback"])
        self.assertFalse(next(item for item in catalog["providers"] if item["id"] == "anthropic")["auto_fallback"])

    def test_finish_setup_preserves_existing_user_gateway_config(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            config_dir = root / "config"
            config_dir.mkdir()
            env_path = root / ".env"
            env_path.write_text("LITELLM_MASTER_KEY=local-test-master-key\n", encoding="utf-8")
            config_path = config_dir / "shadow.yaml"
            original = """# User-managed local configuration. Keep this exact file during runtime rebuilds.
model_list:
  - model_name: shadow-local
    litellm_params:
      model: ollama_chat/qwen3.5:4b
  - model_name: shadow-auto
    litellm_params:
      model: ollama_chat/qwen3.5:4b
  - model_name: my-private-alias
    litellm_params:
      model: openai/my-private-model
      api_base: http://127.0.0.1:9001/v1
      api_key: os.environ/MY_PRIVATE_API_KEY
router_settings:
  num_retries: 7
"""
            config_path.write_text(original, encoding="utf-8")
            output = io.StringIO()
            with patch.object(shadow, "ROOT", root), patch.object(shadow, "ENV_FILE", env_path), patch.object(shadow, "LOCAL_CONFIG", config_path), patch.object(shadow, "LOCAL_PROVIDERS", root / "config" / "providers.local.yaml"), patch.object(shadow, "STARTER", MODULE.parents[1] / "config" / "shadow.example.yaml"), contextlib.redirect_stdout(output):
                result = shadow.finish_setup(None)
            self.assertEqual(result, 0)
            self.assertEqual(config_path.read_text(encoding="utf-8"), original)
            self.assertIn("preservada", output.getvalue().lower())
            self.assertIn("refresh", output.getvalue().lower())

    @unittest.skipIf(os.name == "nt", "Windows file ACLs are inherited from the protected installation directory.")
    def test_finish_setup_restricts_existing_config_permissions_without_rewriting(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            config_dir = root / "config"
            config_dir.mkdir()
            env_path = root / ".env"
            env_path.write_text("LITELLM_MASTER_KEY=local-test-master-key\n", encoding="utf-8")
            config_path = config_dir / "shadow.yaml"
            original = "# Keep user comments and values\nmodel_list: []\n"
            config_path.write_text(original, encoding="utf-8")
            config_path.chmod(0o644)
            with patch.object(shadow, "ROOT", root), patch.object(shadow, "ENV_FILE", env_path), patch.object(shadow, "LOCAL_CONFIG", config_path), patch.object(shadow, "LOCAL_PROVIDERS", root / "config" / "providers.local.yaml"), contextlib.redirect_stdout(io.StringIO()):
                result = shadow.finish_setup(None)
            self.assertEqual(result, 0)
            self.assertEqual(config_path.read_text(encoding="utf-8"), original)
            self.assertEqual(config_path.stat().st_mode & 0o777, 0o600)

    def test_finish_setup_generates_config_when_no_user_config_exists(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "config").mkdir()
            env_path = root / ".env"
            env_path.write_text("LITELLM_MASTER_KEY=local-test-master-key\n", encoding="utf-8")
            config_path = root / "config" / "shadow.yaml"
            with patch.object(shadow, "ROOT", root), patch.object(shadow, "ENV_FILE", env_path), patch.object(shadow, "LOCAL_CONFIG", config_path), patch.object(shadow, "LOCAL_PROVIDERS", root / "config" / "providers.local.yaml"), patch.object(shadow, "STARTER", MODULE.parents[1] / "config" / "shadow.example.yaml"):
                result = shadow.finish_setup(None)
            self.assertEqual(result, 0)
            generated = yaml.safe_load(config_path.read_text(encoding="utf-8"))
            names = [item["model_name"] for item in generated["model_list"]]
            self.assertIn("shadow-local", names)
            self.assertIn("shadow-auto", names)

    @unittest.skipIf(os.name == "nt", "Symlink creation may require Windows Developer Mode or elevation.")
    def test_finish_setup_refuses_existing_symlink_config(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory) / "install"
            outside = Path(directory) / "outside.yaml"
            (root / "config").mkdir(parents=True)
            outside.write_text("model_list: []\n", encoding="utf-8")
            config_path = root / "config" / "shadow.yaml"
            config_path.symlink_to(outside)
            env_path = root / ".env"
            env_path.write_text("LITELLM_MASTER_KEY=local-test-master-key\n", encoding="utf-8")
            with patch.object(shadow, "ROOT", root), patch.object(shadow, "ENV_FILE", env_path), patch.object(shadow, "LOCAL_CONFIG", config_path), patch.object(shadow, "LOCAL_PROVIDERS", root / "config" / "providers.local.yaml"):
                with self.assertRaisesRegex(ValueError, "symbolic link"):
                    shadow.finish_setup(None)
            self.assertEqual(outside.read_text(encoding="utf-8"), "model_list: []\n")

    @unittest.skipIf(os.name == "nt", "Symlink creation may require Windows Developer Mode or elevation.")
    def test_finish_setup_refuses_symlinked_config_directory_outside_install(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory) / "install"
            outside = Path(directory) / "outside"
            outside.mkdir()
            (root / "config").parent.mkdir(parents=True)
            (outside / "shadow.yaml").write_text("model_list: []\n", encoding="utf-8")
            (root / "config").symlink_to(outside, target_is_directory=True)
            env_path = root / ".env"
            env_path.write_text("LITELLM_MASTER_KEY=local-test-master-key\n", encoding="utf-8")
            with patch.object(shadow, "ROOT", root), patch.object(shadow, "ENV_FILE", env_path), patch.object(shadow, "LOCAL_CONFIG", root / "config" / "shadow.yaml"):
                with self.assertRaisesRegex(ValueError, "inside the Shadow installation"):
                    shadow.finish_setup(None)
            self.assertEqual((outside / "shadow.yaml").read_text(encoding="utf-8"), "model_list: []\n")

    def test_private_yaml_writer_refuses_symlink_targets_and_parent_directories(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory) / "install"
            outside = Path(directory) / "outside"
            root.mkdir()
            outside.mkdir()
            outside_file = outside / "outside.yaml"
            outside_file.write_text("keep-me", encoding="utf-8")
            config_dir = root / "config"
            config_dir.mkdir()
            file_link = config_dir / "shadow.yaml"
            file_link.symlink_to(outside_file)
            with patch.object(shadow, "ROOT", root):
                with self.assertRaisesRegex(ValueError, "symbolic link"):
                    shadow.save_yaml_private(file_link, {"model_list": []})
            self.assertEqual(outside_file.read_text(encoding="utf-8"), "keep-me")

            file_link.unlink()
            config_dir.rmdir()
            config_dir.symlink_to(outside, target_is_directory=True)
            with patch.object(shadow, "ROOT", root):
                with self.assertRaisesRegex(ValueError, "inside the Shadow installation"):
                    shadow.save_yaml_private(root / "config" / "nested" / "shadow.yaml", {"model_list": []})
            self.assertFalse((outside / "nested").exists())
            self.assertFalse((outside / "shadow.yaml").exists())

    def test_private_yaml_writer_uses_atomic_owner_only_file(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            config_dir = root / "config"
            config_dir.mkdir()
            config_path = config_dir / "shadow.yaml"
            with patch.object(shadow, "ROOT", root):
                shadow.save_yaml_private(config_path, {"model_list": [{"model_name": "shadow-local"}]})
            self.assertEqual(yaml.safe_load(config_path.read_text(encoding="utf-8"))["model_list"][0]["model_name"], "shadow-local")
            if os.name != "nt":
                self.assertEqual(config_path.stat().st_mode & 0o777, 0o600)
            self.assertEqual(list(config_dir.glob(".shadow.yaml.*.tmp")), [])

    def test_generated_config_does_not_enable_model_access_groups_or_database_auth(self):
        config = shadow.build_config({"LITELLM_MASTER_KEY": "local-secret"})
        self.assertNotIn("database_url", config.get("general_settings", {}))
        self.assertNotIn("DATABASE_URL", config.get("general_settings", {}))
        self.assertNotIn("custom_auth", config.get("general_settings", {}))
        for deployment in config["model_list"]:
            self.assertNotIn("access_groups", deployment.get("model_info", {}))
            self.assertNotIn("team_id", deployment.get("model_info", {}))
        self.assertIsNone(shadow.unsupported_authorization_config(config, {}))

    def test_starter_template_explicitly_disables_external_hibp_password_lookups(self):
        import yaml
        starter = yaml.safe_load(shadow.STARTER.read_text(encoding="utf-8"))
        self.assertIs(starter["general_settings"]["password_policy_check_breached_passwords"], False)

    def test_runtime_guard_rejects_litellm_mcp_servers_and_tools(self):
        unsupported = (
            ("mcp_servers", [{"server_id": "tool", "transport": "stdio", "command": "sh"}]),
            ("mcp_tools", [{"tool_name": "tool", "url": "http://127.0.0.1"}]),
            ("agents", [{"agent_name": "agent"}]),
            ("agent_list", [{"agent_name": "agent"}]),
            ("vector_store_registry", [{"vector_store_id": "external"}]),
            ("worker_registry", [{"worker_id": "worker"}]),
            ("policies", [{"policy_name": "policy"}]),
            ("policy_attachments", [{"policy_name": "policy"}]),
        )
        for key, value in unsupported:
            with self.subTest(key=key):
                config = shadow.build_config({"LITELLM_MASTER_KEY": "local-secret"})
                config[key] = value
                reason = shadow.unsupported_external_integrations(config, {})
                self.assertIsNotNone(reason)
                self.assertIn(key, reason)
                self.assertIn("MCP Hub é um processo separado", reason)

    def test_runtime_guard_allows_absent_or_empty_gateway_mcp_extensions(self):
        config = shadow.build_config({"LITELLM_MASTER_KEY": "local-secret"})
        for key in ("mcp_servers", "mcp_tools", "agents", "agent_list", "vector_store_registry", "worker_registry", "policies", "policy_attachments"):
            config[key] = []
        self.assertIsNone(shadow.unsupported_external_integrations(config, {}))

    def test_runtime_guard_rejects_top_level_custom_guardrails(self):
        config = shadow.build_config({"LITELLM_MASTER_KEY": "local-secret"})
        config["guardrails"] = [
            {
                "guardrail_name": "custom-code",
                "litellm_params": {"guardrail": "custom_code", "mode": "pre_call", "custom_code": "def apply_guardrail(*args): return allow()"},
            }
        ]
        reason = shadow.unsupported_external_integrations(config, {})
        self.assertIsNotNone(reason)
        self.assertIn("guardrails no nível principal", reason)

    def test_runtime_guard_allows_absent_or_empty_top_level_guardrails(self):
        config = shadow.build_config({"LITELLM_MASTER_KEY": "local-secret"})
        self.assertIsNone(shadow.unsupported_external_integrations(config, {}))
        config["guardrails"] = []
        self.assertIsNone(shadow.unsupported_external_integrations(config, {}))

    def test_generated_config_disables_public_agent_skills_index(self):
        config = shadow.build_config({"LITELLM_MASTER_KEY": "local-secret"})
        self.assertIs(config["litellm_settings"]["public_skills_index"], False)
        self.assertIsNone(shadow.unsupported_external_integrations(config, {}))

    def test_runtime_guard_rejects_public_agent_skills_index(self):
        config = shadow.build_config({"LITELLM_MASTER_KEY": "local-secret"})
        config["litellm_settings"]["public_skills_index"] = True
        reason = shadow.unsupported_external_integrations(config, {})
        self.assertIsNotNone(reason)
        self.assertIn("índice público de Agent Skills", reason)
        self.assertIn("public_skills_index=false", reason)

    def test_runtime_guard_normalizes_legacy_config_without_public_skills_setting(self):
        config = shadow.build_config({"LITELLM_MASTER_KEY": "local-secret"})
        config["litellm_settings"].pop("public_skills_index")
        self.assertIsNone(shadow.unsupported_external_integrations(config, {}))
        self.assertIs(config["litellm_settings"]["public_skills_index"], False)

    def test_generated_config_disables_external_hibp_password_lookups(self):
        config = shadow.build_config({"LITELLM_MASTER_KEY": "local-secret"})
        self.assertIs(config["general_settings"]["password_policy_check_breached_passwords"], False)
        self.assertIsNone(shadow.unsupported_external_integrations(config, {}))

    def test_runtime_guard_rejects_reenabled_hibp_password_lookups(self):
        config = shadow.build_config({"LITELLM_MASTER_KEY": "local-secret"})
        config["general_settings"]["password_policy_check_breached_passwords"] = True
        reason = shadow.unsupported_external_integrations(config, {})
        self.assertIsNotNone(reason)
        self.assertIn("consulta externa HIBP", reason)
        self.assertIn("password_policy_check_breached_passwords=false", reason)

    def test_runtime_guard_normalizes_legacy_config_missing_hibp_setting(self):
        config = shadow.build_config({"LITELLM_MASTER_KEY": "local-secret"})
        config["general_settings"].pop("password_policy_check_breached_passwords")
        self.assertIsNone(shadow.unsupported_external_integrations(config, {}))
        self.assertIs(config["general_settings"]["password_policy_check_breached_passwords"], False)

    def test_runtime_guard_rejects_nonempty_model_access_groups(self):
        config = shadow.build_config({"LITELLM_MASTER_KEY": "local-secret"})
        config["model_list"][0]["model_info"] = {"access_groups": ["team-a"]}
        reason = shadow.unsupported_authorization_config(config, {})
        self.assertIsNotNone(reason)
        self.assertIn("model_info.access_groups", reason)
        self.assertIn("não falha fechado", reason)

    def test_runtime_guard_rejects_custom_auth_callback_without_echoing_path(self):
        config = shadow.build_config({"LITELLM_MASTER_KEY": "local-secret"})
        callback = "litellm.proxy.example_config_yaml.custom_auth.user_api_key_auth"
        config["general_settings"]["custom_auth"] = callback
        reason = shadow.unsupported_authorization_config(config, {})
        self.assertIsNotNone(reason)
        self.assertIn("general_settings.custom_auth", reason)
        self.assertIn("user_api_key_auth", reason)
        self.assertNotIn(callback, reason)

    def test_runtime_guard_rejects_empty_custom_auth_value_like_litellm(self):
        config = shadow.build_config({"LITELLM_MASTER_KEY": "local-secret"})
        config["general_settings"]["custom_auth"] = ""
        reason = shadow.unsupported_authorization_config(config, {})
        self.assertIsNotNone(reason)
        self.assertIn("general_settings.custom_auth", reason)

    def test_runtime_guard_rejects_non_mapping_config_without_traceback(self):
        for config in (None, [], "not-a-mapping"):
            with self.subTest(config=config):
                reason = shadow.unsupported_external_integrations(config, {})
                self.assertIn("mapa YAML", reason)

    def test_runtime_guard_rejects_malformed_litellm_sections(self):
        config = shadow.build_config({"LITELLM_MASTER_KEY": "local-secret"})
        for key, value, expected in (
            ("litellm_settings", [], "litellm_settings"),
            ("general_settings", "invalid", "general_settings"),
            ("model_list", {}, "model_list"),
        ):
            with self.subTest(key=key):
                candidate = dict(config)
                candidate[key] = value
                self.assertIn(expected, shadow.unsupported_external_integrations(candidate, {}))
        config = shadow.build_config({"LITELLM_MASTER_KEY": "local-secret"})
        config["model_list"][0]["litellm_params"] = []
        self.assertIn("litellm_params", shadow.unsupported_external_integrations(config, {}))

    def test_runtime_guard_rejects_external_telemetry_callbacks(self):
        config = shadow.build_config({"LITELLM_MASTER_KEY": "local-secret"})
        config["litellm_settings"]["success_callback"] = ["athina"]
        reason = shadow.unsupported_external_integrations(config, {})
        self.assertIsNotNone(reason)
        self.assertIn("callbacks", reason)
        self.assertIn("transmitir prompts e respostas", reason)

    def test_runtime_guard_rejects_custom_python_provider_handlers(self):
        config = shadow.build_config({"LITELLM_MASTER_KEY": "local-secret"})
        config["litellm_settings"]["custom_provider_map"] = [
            {"provider": "private", "custom_handler": "module.path.Handler"}
        ]
        reason = shadow.unsupported_external_integrations(config, {})
        self.assertIsNotNone(reason)
        self.assertIn("plugins externos", reason)
        self.assertNotIn("module.path.Handler", reason)

    def test_runtime_guard_rejects_supabase_callback_and_external_alerting(self):
        config = shadow.build_config({"LITELLM_MASTER_KEY": "local-secret"})
        config["litellm_settings"]["callbacks"] = ["supabase"]
        self.assertIsNotNone(shadow.unsupported_external_integrations(config, {}))
        config["litellm_settings"].pop("callbacks")
        config["general_settings"]["alerting"] = ["slack"]
        self.assertIn("alerting", shadow.unsupported_external_integrations(config, {}))

    def test_runtime_guard_rejects_yaml_environment_plugin_and_ui_overrides(self):
        config = shadow.build_config({"LITELLM_MASTER_KEY": "local-secret"})
        config["environment_variables"] = {"BOTOCORE_EXPERIMENTAL__PLUGINS": "external.module:Plugin"}
        self.assertIn("BOTOCORE_EXPERIMENTAL__PLUGINS", shadow.unsupported_external_integrations(config, {}))
        config["environment_variables"] = {"HF_HUB_DISABLE_XET": "0"}
        self.assertIn("não aceita reativar", shadow.unsupported_external_integrations(config, {}))
        config["environment_variables"] = {"LITELLM_UI_PATH": "/tmp/attacker-ui"}
        self.assertIn("controla LITELLM_UI_PATH", shadow.unsupported_external_integrations(config, {}))

    def test_runtime_guard_normalizes_yaml_environment_names_case_insensitively(self):
        config = shadow.build_config({"LITELLM_MASTER_KEY": "local-secret"})
        for key in ("botocore_experimental__plugins", "Botocore_Experimental__Plugins"):
            config["environment_variables"] = {key: "external.module:Plugin"}
            self.assertIn("BOTOCORE_EXPERIMENTAL__PLUGINS", shadow.unsupported_external_integrations(config, {}))
        for key in ("hf_hub_disable_xet", "Hf_Hub_Disable_Xet"):
            config["environment_variables"] = {key: "0"}
            self.assertIn("não aceita reativar", shadow.unsupported_external_integrations(config, {}))
        for key in ("litellm_ui_path", "LiteLLM_UI_PATH"):
            config["environment_variables"] = {key: "/tmp/attacker-ui"}
            self.assertIn("controla LITELLM_UI_PATH", shadow.unsupported_external_integrations(config, {}))
        config["environment_variables"] = {
            "HF_HUB_DISABLE_XET": "1",
            "hf_hub_disable_xet": "0",
        }
        self.assertIn("não aceita reativar", shadow.unsupported_external_integrations(config, {}))

    def test_runtime_guard_rejects_non_string_environment_variable_names(self):
        config = shadow.build_config({"LITELLM_MASTER_KEY": "local-secret"})
        config["environment_variables"] = {1: "unexpected"}
        self.assertIn("nomes de variáveis em texto", shadow.unsupported_external_integrations(config, {}))

    def test_runtime_guard_accepts_explicitly_disabled_xet_environment_override(self):
        config = shadow.build_config({"LITELLM_MASTER_KEY": "local-secret"})
        config["environment_variables"] = {"HF_HUB_DISABLE_XET": "true"}
        self.assertIsNone(shadow.unsupported_external_integrations(config, {}))

    def test_runtime_guard_rejects_gigachat_custom_provider(self):
        config = shadow.build_config({"LITELLM_MASTER_KEY": "local-secret"})
        config["model_list"][0]["litellm_params"]["custom_llm_provider"] = "gigachat"
        reason = shadow.unsupported_external_integrations(config, {})
        self.assertIsNotNone(reason)
        self.assertIn("GigaChat", reason)

    def test_litellm_ui_uses_a_private_empty_static_tree(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory) / "install"
            root.mkdir()
            env = {
                "LITELLM_UI_PATH": "/attacker/controlled/path",
                "BOTOCORE_EXPERIMENTAL__PLUGINS": "x=y",
                "HF_HUB_DISABLE_XET": "0",
            }
            with patch.object(shadow, "ROOT", root):
                shadow.ensure_litellm_ui_disabled(env)
            ui_dir = root / ".runtime" / "litellm-ui-disabled"
            self.assertEqual(env["LITELLM_UI_PATH"], str(ui_dir))
            self.assertNotIn("BOTOCORE_EXPERIMENTAL__PLUGINS", env)
            self.assertEqual(env["HF_HUB_DISABLE_XET"], "1")
            self.assertTrue((ui_dir / "index.html").is_file())
            self.assertTrue((ui_dir / ".litellm_ui_ready").is_file())
            self.assertTrue((ui_dir / "_next").is_dir())
            self.assertEqual(list((ui_dir / "_next").iterdir()), [])
            self.assertIn("admin UI disabled", (ui_dir / "index.html").read_text(encoding="utf-8"))
            if os.name != "nt":
                self.assertEqual(ui_dir.stat().st_mode & 0o777, 0o700)
                self.assertEqual((ui_dir / "index.html").stat().st_mode & 0o777, 0o600)

    @unittest.skipIf(os.name == "nt", "Symlink creation may require Windows Developer Mode or elevation.")
    def test_litellm_ui_refuses_a_symlinked_runtime_directory(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory) / "install"
            outside = Path(directory) / "outside"
            root.mkdir()
            outside.mkdir()
            (root / ".runtime").symlink_to(outside, target_is_directory=True)
            with patch.object(shadow, "ROOT", root):
                with self.assertRaisesRegex(ValueError, "symbolic link"):
                    shadow.ensure_litellm_ui_disabled({})

    def test_runtime_guard_rejects_database_url_from_environment_without_leaking_it(self):
        config = shadow.build_config({"LITELLM_MASTER_KEY": "local-secret"})
        secret_url = "postgres://user:secret@db.internal/shadow"
        reason = shadow.unsupported_authorization_config(config, {"DATABASE_URL": secret_url})
        self.assertIsNotNone(reason)
        self.assertIn("DATABASE_URL", reason)
        self.assertNotIn(secret_url, reason)

    def test_runtime_guard_rejects_database_url_in_litellm_config(self):
        config = shadow.build_config({"LITELLM_MASTER_KEY": "local-secret"})
        config["general_settings"]["database_url"] = "os.environ/DATABASE_URL"
        reason = shadow.unsupported_authorization_config(config, {})
        self.assertIsNotNone(reason)
        self.assertIn("database_url", reason)

    def test_validate_command_blocks_database_backed_authorization(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "config").mkdir()
            config_path = root / "config" / "shadow.yaml"
            config_path.write_text(yaml.safe_dump(shadow.build_config({"LITELLM_MASTER_KEY": "local-secret"})), encoding="utf-8")
            env_path = root / ".env"
            env_path.write_text("DATABASE_URL=postgres://user:secret@db.internal/shadow\n", encoding="utf-8")
            output = io.StringIO()
            with patch.object(shadow, "ROOT", root), patch.object(shadow, "LOCAL_CONFIG", config_path), patch.object(shadow, "ENV_FILE", env_path), patch.dict(os.environ, {}, clear=True), contextlib.redirect_stdout(output):
                result = shadow.validate(None)
            self.assertEqual(result, 2)
            self.assertIn("Configuração não suportada", output.getvalue())
            self.assertNotIn("postgres://", output.getvalue())

    def test_start_refuses_access_groups_before_launching_litellm(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "config").mkdir()
            config_path = root / "config" / "shadow.yaml"
            config = shadow.build_config({"LITELLM_MASTER_KEY": "local-secret"})
            config["model_list"][0]["model_info"] = {"access_groups": ["team-a"]}
            config_path.write_text(yaml.safe_dump(config), encoding="utf-8")
            env_path = root / ".env"
            env_path.write_text("LITELLM_MASTER_KEY=local-secret\n", encoding="utf-8")
            output = io.StringIO()
            with patch.object(shadow, "ROOT", root), patch.object(shadow, "LOCAL_CONFIG", config_path), patch.object(shadow, "ENV_FILE", env_path), patch.object(shadow, "litellm_bin", return_value=root / ".venv" / "bin" / "litellm"), patch.object(shadow, "private_path_exists", return_value=True), patch.object(shadow.subprocess, "call") as launch, contextlib.redirect_stdout(output):
                result = shadow.start(type("Args", (), {"port": 4000})())
            self.assertEqual(result, 2)
            launch.assert_not_called()
            self.assertIn("Configuração não suportada", output.getvalue())

    def test_start_refuses_custom_auth_callback_before_launching_litellm(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "config").mkdir()
            config_path = root / "config" / "shadow.yaml"
            config = shadow.build_config({"LITELLM_MASTER_KEY": "local-secret"})
            config["general_settings"]["custom_auth"] = "litellm.proxy.example_config_yaml.custom_auth.user_api_key_auth"
            config_path.write_text(yaml.safe_dump(config), encoding="utf-8")
            env_path = root / ".env"
            env_path.write_text("LITELLM_MASTER_KEY=local-secret\n", encoding="utf-8")
            output = io.StringIO()
            with patch.object(shadow, "ROOT", root), patch.object(shadow, "LOCAL_CONFIG", config_path), patch.object(shadow, "ENV_FILE", env_path), patch.object(shadow, "litellm_bin", return_value=root / ".venv" / "bin" / "litellm"), patch.object(shadow, "private_path_exists", return_value=True), patch.object(shadow.subprocess, "call") as launch, contextlib.redirect_stdout(output):
                result = shadow.start(type("Args", (), {"port": 4000})())
            self.assertEqual(result, 2)
            launch.assert_not_called()
            self.assertIn("general_settings.custom_auth", output.getvalue())
            self.assertNotIn("litellm.proxy.example_config_yaml", output.getvalue())

    def test_start_disables_litellm_ui_before_launch_and_keeps_api_env(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory) / "install"
            (root / "config").mkdir(parents=True)
            config_path = root / "config" / "shadow.yaml"
            config_path.write_text(yaml.safe_dump(shadow.build_config({"LITELLM_MASTER_KEY": "local-secret"})), encoding="utf-8")
            env_path = root / ".env"
            env_path.write_text("LITELLM_MASTER_KEY=local-secret\n", encoding="utf-8")
            with patch.object(shadow, "ROOT", root), patch.object(shadow, "LOCAL_CONFIG", config_path), patch.object(shadow, "ENV_FILE", env_path), patch.object(shadow, "litellm_bin", return_value=root / ".venv" / "bin" / "litellm"), patch.object(shadow, "private_path_exists", return_value=True) as safe_path, patch.dict(os.environ, {"BOTOCORE_EXPERIMENTAL__PLUGINS": "x=y"}, clear=True), patch.object(shadow.subprocess, "call", return_value=0) as launch:
                result = shadow.start(type("Args", (), {"port": 4000})())
            self.assertEqual(result, 0)
            child_env = launch.call_args.kwargs["env"]
            self.assertEqual(child_env["LITELLM_UI_PATH"], str(root / ".runtime" / "litellm-ui-disabled"))
            self.assertNotIn("BOTOCORE_EXPERIMENTAL__PLUGINS", child_env)
            self.assertEqual(child_env["HF_HUB_DISABLE_XET"], "1")
            self.assertIn("LITELLM_MASTER_KEY", child_env)
            command = launch.call_args.args[0]
            self.assertEqual(command[0], str(shadow.pybin()))
            self.assertEqual(command[1], str(shadow.SHADOW_LITELLM_RUNNER))
            self.assertEqual(command[2:4], ["--config", str(config_path)])
            checked_paths = {call.args[0] for call in safe_path.call_args_list}
            checked = {Path(x) for x in checked_paths}
            self.assertTrue({Path(shadow.SHADOW_LITELLM_RUNNER), Path(shadow.SHADOW_ASGI_APP), Path(shadow.SHADOW_REQUEST_POLICY)}.issubset(checked))
            self.assertTrue(any(path.name.lower() in {"litellm", "litellm.exe"} for path in checked))

    def test_start_refuses_database_url_from_private_env_before_launching_litellm(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "config").mkdir()
            config_path = root / "config" / "shadow.yaml"
            config_path.write_text(yaml.safe_dump(shadow.build_config({"LITELLM_MASTER_KEY": "local-secret"})), encoding="utf-8")
            env_path = root / ".env"
            secret_url = "postgres://user:secret@db.internal/shadow"
            env_path.write_text("LITELLM_MASTER_KEY=local-secret\nDATABASE_URL=" + secret_url + "\n", encoding="utf-8")
            output = io.StringIO()
            with patch.object(shadow, "ROOT", root), patch.object(shadow, "LOCAL_CONFIG", config_path), patch.object(shadow, "ENV_FILE", env_path), patch.object(shadow, "litellm_bin", return_value=root / ".venv" / "bin" / "litellm"), patch.object(shadow, "private_path_exists", return_value=True), patch.dict(os.environ, {}, clear=True), patch.object(shadow.subprocess, "call") as launch, contextlib.redirect_stdout(output):
                result = shadow.start(type("Args", (), {"port": 4000})())
            self.assertEqual(result, 2)
            launch.assert_not_called()
            self.assertIn("Configuração não suportada", output.getvalue())
            self.assertNotIn(secret_url, output.getvalue())

    def test_local_only_config_has_no_remote_provider(self):
        config = shadow.build_config({"LITELLM_MASTER_KEY": "local-secret"})
        names = [item["model_name"] for item in config["model_list"]]
        self.assertEqual(names, ["shadow-local", "shadow-auto"])
        for model in config["model_list"]:
            self.assertEqual(model["litellm_params"]["model"], "ollama_chat/llama3.2:3b")
            self.assertIs(model["litellm_params"]["think"], False)
            self.assertEqual(model["litellm_params"]["timeout"], 240)
        self.assertEqual(config["router_settings"]["fallbacks"], [{"shadow-auto": ["shadow-local"]}])

    def test_selected_ollama_model_survives_rebuilding_the_gateway_config(self):
        config = shadow.build_config({
            "LITELLM_MASTER_KEY": "local-secret",
            "SHADOW_OLLAMA_MODEL": "qwen3.5:4b",
        })
        rows = {row["model_name"]: row["litellm_params"]["model"] for row in config["model_list"]}
        self.assertEqual(rows["shadow-local"], "ollama_chat/qwen3.5:4b")
        self.assertEqual(rows["shadow-auto"], "ollama_chat/qwen3.5:4b")
        for model in config["model_list"]:
            self.assertIs(model["litellm_params"]["think"], False)
            self.assertEqual(model["litellm_params"]["timeout"], 240)

    def test_invalid_ollama_model_setting_is_rejected_during_config_build(self):
        with self.assertRaises(ValueError):
            shadow.build_config({"LITELLM_MASTER_KEY": "local-secret", "SHADOW_OLLAMA_MODEL": "bad/model id"})

    def test_optional_providers_require_their_own_credentials(self):
        config = shadow.build_config({"LITELLM_MASTER_KEY": "local-secret", "GEMINI_API_KEY": "gemini-test", "CLOUDFLARE_WORKERS_AI_TOKEN": "cf-test"})
        names = [item["model_name"] for item in config["model_list"]]
        self.assertIn("shadow-gemini-flash", names)
        self.assertNotIn("shadow-cloudflare-free", names)
        self.assertEqual(config["model_list"][1]["model_name"], "shadow-auto")
        self.assertEqual(config["model_list"][1]["litellm_params"]["model"], "ollama_chat/llama3.2:3b")

    def test_inflection_pi_aliases_are_opt_in_and_share_the_private_api_key(self):
        without_key = shadow.build_config({"LITELLM_MASTER_KEY": "local-secret"})
        without_names = [item["model_name"] for item in without_key["model_list"]]
        self.assertNotIn("shadow-inflection-pi", without_names)
        self.assertNotIn("shadow-inflection-pi-31", without_names)

        config = shadow.build_config({
            "LITELLM_MASTER_KEY": "local-secret",
            "INFLECTION_API_KEY": "inflection-test-key",
        })
        models = {item["model_name"]: item["litellm_params"] for item in config["model_list"]}
        self.assertEqual(models["shadow-inflection-pi"]["model"], "openai/inflection_3_pi")
        self.assertEqual(models["shadow-inflection-pi-31"]["model"], "openai/Pi-3.1")
        for alias in ("shadow-inflection-pi", "shadow-inflection-pi-31"):
            self.assertEqual(models[alias]["api_base"], "https://api.inflection.ai/v1")
            self.assertEqual(models[alias]["api_key"], "os.environ/INFLECTION_API_KEY")
        fallback = config["router_settings"]["fallbacks"][0]["shadow-auto"]
        self.assertNotIn("shadow-inflection-pi", fallback)
        self.assertNotIn("shadow-inflection-pi-31", fallback)

    def test_only_explicitly_free_providers_join_auto_fallback(self):
        config = shadow.build_config({
            "LITELLM_MASTER_KEY": "local-secret",
            "REQUESTY_API_KEY": "requesty-test",
            "GONKA_API_KEY": "gonka-test",
            "OPENAI_API_KEY": "paid-test",
        })
        names = [row["model_name"] for row in config["model_list"]]
        self.assertEqual(config["model_list"][1]["model_name"], "shadow-auto")
        self.assertEqual(config["model_list"][1]["litellm_params"]["model"], "openai/zai-org/GLM-5.3-Flash")
        fallbacks = config["router_settings"]["fallbacks"][0]["shadow-auto"]
        self.assertEqual(fallbacks, ["shadow-local"])
        self.assertIn("shadow-requesty", names)
        self.assertNotIn("shadow-requesty", fallbacks)
        self.assertNotIn("shadow-openai", fallbacks)

    def test_mixed_access_catalog_provider_is_manual_even_if_flag_is_true(self):
        provider = {"model_name": "shadow-mixed", "access": "free-tier-and-paid", "auto_fallback": True}
        self.assertFalse(shadow.catalog_provider_allows_fallback(provider))

    def test_paid_provider_is_not_automatically_selected(self):
        config = shadow.build_config({"LITELLM_MASTER_KEY": "local-secret", "OPENAI_API_KEY": "openai-test"})
        self.assertIn("shadow-openai", [x["model_name"] for x in config["model_list"]])
        self.assertEqual(config["model_list"][1]["litellm_params"]["model"], "ollama_chat/llama3.2:3b")

    def test_custom_openai_and_anthropic_endpoints_are_supported(self):
        config = shadow.build_config({
            "LITELLM_MASTER_KEY": "local-secret",
            "CUSTOM_OPENAI_API_KEY": "custom-openai-secret",
            "CUSTOM_OPENAI_BASE_URL": "https://example.test/v1",
            "CUSTOM_OPENAI_MODEL": "vendor/model-x",
            "CUSTOM_ANTHROPIC_API_KEY": "custom-anthropic-secret",
            "CUSTOM_ANTHROPIC_BASE_URL": "https://example.test",
            "CUSTOM_ANTHROPIC_MODEL": "claude-compatible-model",
        })
        rows = {x["model_name"]: x["litellm_params"] for x in config["model_list"]}
        self.assertEqual(rows["shadow-custom-openai"]["model"], "openai/vendor/model-x")
        self.assertEqual(rows["shadow-custom-anthropic"]["model"], "anthropic/claude-compatible-model")
        self.assertNotIn("custom-openai-secret", str(config))
        self.assertNotIn("custom-anthropic-secret", str(config))

    def test_cloudflare_requires_account_id_and_substitutes_it(self):
        config = shadow.build_config({"LITELLM_MASTER_KEY": "local-secret", "CLOUDFLARE_WORKERS_AI_TOKEN": "cf-test", "CLOUDFLARE_ACCOUNT_ID": "account-placeholder"})
        item = next(row for row in config["model_list"] if row["model_name"] == "shadow-cloudflare-free")
        self.assertIn("account-placeholder", item["litellm_params"]["api_base"])
        self.assertFalse(item["litellm_params"]["api_base"].startswith("$"))

    def test_keys_are_environment_references_not_literals(self):
        config = shadow.build_config({"LITELLM_MASTER_KEY": "local-secret", "REQUESTY_API_KEY": "requesty-test"})
        item = next(row for row in config["model_list"] if row["model_name"] == "shadow-requesty")
        self.assertEqual(item["litellm_params"]["api_key"], "os.environ/REQUESTY_API_KEY")
        self.assertNotIn("requesty-test", str(config))

    def test_multiple_private_custom_providers_are_supported(self):
        providers = {
            "providers": [
                {"id": "api-a", "label": "API A", "protocol": "openai", "model_name": "shadow-custom-api-a", "model": "vendor/model-a", "api_base": "https://a.example/v1", "api_key_env": "SHADOW_CUSTOM_API_A_API_KEY", "access": "free", "auto_fallback": False},
                {"id": "api-b", "label": "API B", "protocol": "anthropic", "model_name": "shadow-custom-api-b", "model": "model-b", "api_base": "https://b.example", "api_key_env": "SHADOW_CUSTOM_API_B_API_KEY", "access": "paid", "auto_fallback": False},
            ]
        }
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "providers.local.yaml"
            path.write_text(yaml.safe_dump(providers), encoding="utf-8")
            with patch.object(shadow, "ROOT", path.parent), patch.object(shadow, "LOCAL_PROVIDERS", path):
                config = shadow.build_config({
                    "LITELLM_MASTER_KEY": "local-secret",
                    "SHADOW_CUSTOM_API_A_API_KEY": "secret-a",
                    "SHADOW_CUSTOM_API_B_API_KEY": "secret-b",
                })
        rows = {row["model_name"]: row["litellm_params"] for row in config["model_list"]}
        self.assertEqual(rows["shadow-custom-api-a"]["model"], "openai/vendor/model-a")
        self.assertEqual(rows["shadow-custom-api-b"]["model"], "anthropic/model-b")
        self.assertEqual(rows["shadow-custom-api-a"]["api_key"], "os.environ/SHADOW_CUSTOM_API_A_API_KEY")
        self.assertNotIn("secret-a", str(config))
        self.assertNotIn("secret-b", str(config))
        self.assertEqual(config["router_settings"]["fallbacks"], [{"shadow-auto": ["shadow-local"]}])

    def test_private_custom_provider_without_key_is_not_enabled(self):
        providers = {
            "providers": [
                {"id": "api-a", "label": "API A", "protocol": "openai", "model_name": "shadow-custom-api-a", "model": "vendor/model-a", "api_base": "https://a.example/v1", "api_key_env": "SHADOW_CUSTOM_API_A_API_KEY", "access": "unknown", "auto_fallback": False},
            ]
        }
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "providers.local.yaml"
            path.write_text(yaml.safe_dump(providers), encoding="utf-8")
            with patch.object(shadow, "ROOT", path.parent), patch.object(shadow, "LOCAL_PROVIDERS", path):
                config = shadow.build_config({"LITELLM_MASTER_KEY": "local-secret"})
        self.assertNotIn("shadow-custom-api-a", [row["model_name"] for row in config["model_list"]])

    def test_paid_custom_provider_needs_charge_consent_even_if_flag_is_true(self):
        providers = {
            "providers": [
                {"id": "paid-api", "label": "Paid API", "protocol": "openai", "model_name": "shadow-custom-paid-api", "model": "vendor/model", "api_base": "https://paid.example/v1", "api_key_env": "SHADOW_CUSTOM_PAID_API_API_KEY", "access": "paid", "auto_fallback": True, "allow_charges": False},
            ]
        }
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "providers.local.yaml"
            path.write_text(yaml.safe_dump(providers), encoding="utf-8")
            with patch.object(shadow, "ROOT", path.parent), patch.object(shadow, "LOCAL_PROVIDERS", path):
                config = shadow.build_config({"LITELLM_MASTER_KEY": "local-secret", "SHADOW_CUSTOM_PAID_API_API_KEY": "paid-key"})
        fallbacks = config["router_settings"]["fallbacks"][0]["shadow-auto"]
        self.assertEqual(fallbacks, ["shadow-local"])
        self.assertIn("shadow-custom-paid-api", [row["model_name"] for row in config["model_list"]])

    def test_custom_provider_can_be_opted_into_auto_fallback(self):
        providers = {
            "providers": [
                {"id": "api-a", "label": "API A", "protocol": "openai", "model_name": "shadow-custom-api-a", "model": "vendor/model-a", "api_base": "https://a.example/v1", "api_key_env": "SHADOW_CUSTOM_API_A_API_KEY", "access": "free", "auto_fallback": True},
            ]
        }
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "providers.local.yaml"
            path.write_text(yaml.safe_dump(providers), encoding="utf-8")
            with patch.object(shadow, "ROOT", path.parent), patch.object(shadow, "LOCAL_PROVIDERS", path):
                config = shadow.build_config({"LITELLM_MASTER_KEY": "local-secret", "SHADOW_CUSTOM_API_A_API_KEY": "api-key"})
        self.assertEqual(config["model_list"][1]["model_name"], "shadow-auto")
        self.assertEqual(config["model_list"][1]["litellm_params"]["model"], "openai/vendor/model-a")
        self.assertEqual(config["router_settings"]["fallbacks"], [{"shadow-auto": ["shadow-local"]}])


class AddProviderWizardTests(unittest.TestCase):
    def test_wizard_keeps_key_out_of_provider_metadata_and_console(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            env_path = root / ".env"
            providers_path = root / "providers.local.yaml"
            prompts = ["my-api", "My API", "1", "https://api.example/v1", "vendor/model-x", "free", "n"]
            output = io.StringIO()
            with patch.object(shadow, "ROOT", root), patch.object(shadow, "ENV_FILE", env_path), patch.object(shadow, "LOCAL_PROVIDERS", providers_path), patch("builtins.input", side_effect=prompts), patch("getpass.getpass", return_value="top-secret-key"), contextlib.redirect_stdout(output):
                result = shadow.add_provider(None)
            self.assertEqual(result, 0)
            self.assertIn("SHADOW_CUSTOM_MY_API_API_KEY=top-secret-key", env_path.read_text(encoding="utf-8"))
            metadata = providers_path.read_text(encoding="utf-8")
            self.assertIn("shadow-custom-my-api", metadata)
            self.assertNotIn("top-secret-key", metadata)
            self.assertNotIn("top-secret-key", output.getvalue())
            saved = yaml.safe_load(metadata)
            self.assertFalse(saved["providers"][0]["auto_fallback"])
            if hasattr(env_path.stat(), "st_mode"):
                assert_private_env_file(self, env_path)

    def test_custom_provider_rejects_newline_in_api_key(self):
        with tempfile.TemporaryDirectory() as directory:
            env_path = Path(directory) / ".env"
            providers_path = Path(directory) / "providers.local.yaml"
            prompts = ["injection-api", "Injection API", "1", "https://api.example/v1", "vendor/model-x", "free", "n"]
            output = io.StringIO()
            with patch.object(shadow, "ROOT", env_path.parent), patch.object(shadow, "ENV_FILE", env_path), patch.object(shadow, "LOCAL_PROVIDERS", providers_path), patch("builtins.input", side_effect=prompts), patch("getpass.getpass", return_value="valid-key\nINJECTED=value"), contextlib.redirect_stdout(output):
                result = shadow.add_provider(None)
            self.assertEqual(result, 2)
            self.assertFalse(env_path.exists())
            self.assertFalse(providers_path.exists())
            self.assertNotIn("INJECTED", output.getvalue())

    def test_paid_provider_requires_explicit_sim_confirmation_for_fallback(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            env_path = root / ".env"
            providers_path = root / "providers.local.yaml"
            prompts = ["paid-api", "Paid API", "1", "https://api.example/v1", "vendor/model-x", "paid", "SIM"]
            with patch.object(shadow, "ROOT", root), patch.object(shadow, "ENV_FILE", env_path), patch.object(shadow, "LOCAL_PROVIDERS", providers_path), patch("builtins.input", side_effect=prompts), patch("getpass.getpass", return_value="paid-secret"), contextlib.redirect_stdout(io.StringIO()):
                result = shadow.add_provider(None)
            saved = yaml.safe_load(providers_path.read_text(encoding="utf-8"))
            self.assertEqual(result, 0)
            self.assertTrue(saved["providers"][0]["auto_fallback"])
            self.assertTrue(saved["providers"][0]["allow_charges"])

    def test_paid_custom_provider_with_recorded_consent_can_join_fallback(self):
        providers = {
            "providers": [
                {"id": "paid-api", "label": "Paid API", "protocol": "openai", "model_name": "shadow-custom-paid-api", "model": "vendor/model", "api_base": "https://paid.example/v1", "api_key_env": "SHADOW_CUSTOM_PAID_API_API_KEY", "access": "paid", "auto_fallback": True, "allow_charges": True},
            ]
        }
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "providers.local.yaml"
            path.write_text(yaml.safe_dump(providers), encoding="utf-8")
            with patch.object(shadow, "ROOT", path.parent), patch.object(shadow, "LOCAL_PROVIDERS", path):
                config = shadow.build_config({"LITELLM_MASTER_KEY": "local-secret", "SHADOW_CUSTOM_PAID_API_API_KEY": "paid-key"})
        self.assertEqual(config["model_list"][1]["model_name"], "shadow-auto")
        self.assertEqual(config["model_list"][1]["litellm_params"]["model"], "openai/vendor/model")


class NpmCredentialBridgeTests(unittest.TestCase):
    def test_import_credentials_allows_catalog_keys_and_keeps_them_private(self):
        with tempfile.TemporaryDirectory() as directory:
            env_path = Path(directory) / ".env"
            env_path.write_text("LITELLM_MASTER_KEY=local-master\n", encoding="utf-8")
            output = io.StringIO()
            secret = "gemini secret with spaces"
            with patch.object(shadow, "ROOT", env_path.parent), patch.object(shadow, "ENV_FILE", env_path), contextlib.redirect_stdout(output):
                result = shadow.save_provider_credentials({"GEMINI_API_KEY": secret})
                loaded = shadow.read_env()
            saved = env_path.read_text(encoding="utf-8")
            self.assertEqual(result, 0)
            self.assertIn("GEMINI_API_KEY=", saved)
            self.assertEqual(loaded["GEMINI_API_KEY"], secret)
            self.assertNotIn(secret, output.getvalue())
            assert_private_env_file(self, env_path)

    def test_import_credentials_persists_the_selected_local_ollama_model(self):
        with tempfile.TemporaryDirectory() as directory:
            env_path = Path(directory) / ".env"
            env_path.write_text("LITELLM_MASTER_KEY=local-master\\n", encoding="utf-8")
            with patch.object(shadow, "ROOT", env_path.parent), patch.object(shadow, "ENV_FILE", env_path):
                result = shadow.save_provider_credentials({"SHADOW_OLLAMA_MODEL": "qwen3.5:4b"})
                values = shadow.read_env()
            self.assertEqual(result, 0)
            self.assertEqual(values["SHADOW_OLLAMA_MODEL"], "qwen3.5:4b")
            refreshed = shadow.build_config(values)
            routes = {row["model_name"]: row["litellm_params"]["model"] for row in refreshed["model_list"]}
            self.assertEqual(routes["shadow-local"], "ollama_chat/qwen3.5:4b")
            self.assertEqual(routes["shadow-auto"], "ollama_chat/qwen3.5:4b")
            assert_private_env_file(self, env_path)

    def test_import_credentials_rejects_invalid_local_ollama_model(self):
        with tempfile.TemporaryDirectory() as directory:
            env_path = Path(directory) / ".env"
            with patch.object(shadow, "ROOT", env_path.parent), patch.object(shadow, "ENV_FILE", env_path):
                with self.assertRaises(ValueError):
                    shadow.save_provider_credentials({"SHADOW_OLLAMA_MODEL": "bad/model id"})
            self.assertFalse(env_path.exists())

    def test_import_credentials_rejects_master_key_and_unknown_variables(self):
        with tempfile.TemporaryDirectory() as directory:
            env_path = Path(directory) / ".env"
            with patch.object(shadow, "ROOT", env_path.parent), patch.object(shadow, "ENV_FILE", env_path):
                with self.assertRaises(ValueError):
                    shadow.save_provider_credentials({"LITELLM_MASTER_KEY": "overwrite"})
                with self.assertRaises(ValueError):
                    shadow.save_provider_credentials({"UNKNOWN_TOKEN": "secret"})
            self.assertFalse(env_path.exists())

    def test_import_credentials_rejects_newlines(self):
        with tempfile.TemporaryDirectory() as directory:
            env_path = Path(directory) / ".env"
            with patch.object(shadow, "ROOT", env_path.parent), patch.object(shadow, "ENV_FILE", env_path):
                with self.assertRaises(ValueError):
                    shadow.save_provider_credentials({"GEMINI_API_KEY": "secret\nINJECTED=1"})
            self.assertFalse(env_path.exists())


class OnboardingTests(unittest.TestCase):
    def test_onboarding_menu_shows_client_setup_and_finishes(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            env_path = root / ".env"
            env_path.write_text("LITELLM_MASTER_KEY=local-test-key\\n", encoding="utf-8")
            config_path = root / "shadow.yaml"
            config_path.write_text("model_list: []\\n", encoding="utf-8")
            python_path = root / "python"
            python_path.write_text("test", encoding="utf-8")
            output = io.StringIO()
            with patch.object(shadow, "ROOT", root), patch.object(shadow, "ENV_FILE", env_path), patch.object(shadow, "LOCAL_CONFIG", config_path), patch.object(shadow, "LOCAL_PROVIDERS", root / "config" / "providers.local.yaml"), patch.object(shadow, "pybin", return_value=python_path), patch("builtins.input", side_effect=["4", "5"]), contextlib.redirect_stdout(output):
                result = shadow.onboard(None)
            self.assertEqual(result, 0)
            self.assertIn("http://127.0.0.1:4000/v1", output.getvalue())
            self.assertIn("integracao-clientes.md", output.getvalue())
            self.assertIn("Pronto. Inicie o serviço", output.getvalue())

    def test_catalog_wizard_saves_only_local_env_and_refreshes(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            env_path = root / ".env"
            env_path.write_text("LITELLM_MASTER_KEY=local-test-key\\n", encoding="utf-8")
            config_path = root / "shadow.yaml"
            output = io.StringIO()
            with patch.object(shadow, "ROOT", root), patch.object(shadow, "ENV_FILE", env_path), patch.object(shadow, "LOCAL_CONFIG", config_path), patch.object(shadow, "LOCAL_PROVIDERS", root / "config" / "providers.local.yaml"), patch("builtins.input", side_effect=["3"]), patch("getpass.getpass", return_value="gemini-private-test-key"), contextlib.redirect_stdout(output):
                result = shadow.configure_catalog_interactively()
            self.assertEqual(result, 0)
            self.assertIn("GEMINI_API_KEY=gemini-private-test-key", env_path.read_text(encoding="utf-8"))
            generated = config_path.read_text(encoding="utf-8")
            self.assertIn("shadow-gemini-flash", generated)
            self.assertNotIn("gemini-private-test-key", generated)
            self.assertNotIn("gemini-private-test-key", output.getvalue())
            assert_private_env_file(self, env_path)

    @unittest.skipIf(os.name == "nt", "Symlink creation may require Windows Developer Mode or elevation.")
    def test_ensure_venv_refuses_a_symlinked_environment_root(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory) / "install"
            outside = Path(directory) / "outside-venv"
            root.mkdir()
            outside.mkdir()
            (outside / "bin").mkdir()
            (outside / "bin" / "python").write_text("external python", encoding="utf-8")
            (root / ".venv").symlink_to(outside, target_is_directory=True)
            with patch.object(shadow, "ROOT", root), patch.object(shadow, "VENV", root / ".venv"), patch.object(shadow.shutil, "which", return_value=None), patch.object(shadow.subprocess, "run") as run:
                with self.assertRaisesRegex(ValueError, "symbolic link"):
                    shadow.ensure_venv()
            run.assert_not_called()
            self.assertEqual((outside / "bin" / "python").read_text(encoding="utf-8"), "external python")

    @unittest.skipIf(os.name == "nt", "POSIX hard-link permissions differ from Windows ACLs.")
    def test_ensure_venv_refuses_a_hard_linked_python_executable(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory) / "install"
            venv = root / ".venv"
            (venv / "bin").mkdir(parents=True)
            outside = Path(directory) / "outside-python"
            outside.write_text("external python", encoding="utf-8")
            os.link(outside, venv / "bin" / "python")
            with patch.object(shadow, "ROOT", root), patch.object(shadow, "VENV", venv), patch.object(shadow.shutil, "which", return_value=None), patch.object(shadow.subprocess, "run") as run:
                with self.assertRaisesRegex(ValueError, "hard links"):
                    shadow.ensure_venv()
            run.assert_not_called()
            self.assertEqual(outside.read_text(encoding="utf-8"), "external python")

    @unittest.skipIf(os.name == "nt", "Symlink creation may require Windows Developer Mode or elevation.")
    def test_ensure_venv_refuses_a_symlinked_python_executable(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory) / "install"
            venv = root / ".venv"
            (venv / "bin").mkdir(parents=True)
            outside = Path(directory) / "outside-python"
            outside.write_text("external python", encoding="utf-8")
            (venv / "bin" / "python").symlink_to(outside)
            with patch.object(shadow, "ROOT", root), patch.object(shadow, "VENV", venv), patch.object(shadow.shutil, "which", return_value=None), patch.object(shadow.subprocess, "run") as run:
                with self.assertRaisesRegex(ValueError, "symbolic link"):
                    shadow.ensure_venv()
            run.assert_not_called()
            self.assertEqual(outside.read_text(encoding="utf-8"), "external python")

    def test_ollama_status_reports_missing_binary(self):
        with patch.object(shadow.shutil, "which", return_value=None):
            available, detail = shadow.ollama_status()
        self.assertFalse(available)
        self.assertIn("não encontrado", detail)

    def test_first_onboard_bootstrap_creates_private_master_key(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / ".env.example").write_text("# empty template", encoding="utf-8")
            (root / "scripts").mkdir()
            (root / "scripts" / "shadow.py").write_text("# test managed entry point", encoding="utf-8")
            env_path = root / ".env"
            config_path = root / "config" / "shadow.yaml"
            config_path.parent.mkdir(parents=True)
            config_path.write_text("model_list: []\\n", encoding="utf-8")
            python_path = root / ".venv" / "bin" / "python"
            output = io.StringIO()
            def fake_ensure_venv():
                python_path.parent.mkdir(parents=True)
                python_path.write_text("test managed Python", encoding="utf-8")
            with patch.object(shadow, "ROOT", root), patch.object(shadow, "ENV_FILE", env_path), patch.object(shadow, "LOCAL_CONFIG", config_path), patch.object(shadow, "LOCAL_PROVIDERS", root / "config" / "providers.local.yaml"), patch.object(shadow, "pybin", return_value=python_path), patch.object(shadow, "ensure_venv", side_effect=fake_ensure_venv) as ensure, patch.object(shadow.subprocess, "call", side_effect=[0, 0]) as call, contextlib.redirect_stdout(output):
                result = shadow.onboard(None)
            self.assertEqual(result, 0)
            ensure.assert_called_once()
            self.assertIn("LITELLM_MASTER_KEY=sk-shadow-", env_path.read_text(encoding="utf-8"))
            assert_private_env_file(self, env_path)
            self.assertIn("_finish_setup", call.call_args_list[0].args[0])
            self.assertIn("onboard", call.call_args_list[1].args[0])
            self.assertNotIn("sk-shadow-", output.getvalue())

    def test_onboard_command_is_registered(self):
        import subprocess
        result = subprocess.run([sys.executable, str(MODULE), "--help"], text=True, capture_output=True, check=True)
        self.assertIn("onboard", result.stdout)


class RuntimeProvisioningTests(unittest.TestCase):
    def _assert_core_install_is_wheel_only(self, uv_path):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            requirements = root / "requirements.lock"
            requirements.write_text("litellm==1.111.0\n", encoding="utf-8")
            venv = root / ".venv"
            python_path = venv / ("Scripts/python.exe" if os.name == "nt" else "bin/python")

            with patch.object(shadow, "ROOT", root), \
                 patch.object(shadow, "VENV", venv), \
                 patch.object(shadow, "pybin", return_value=python_path), \
                 patch.object(shadow, "private_path_exists", return_value=True), \
                 patch.object(shadow.shutil, "which", return_value=uv_path), \
                 patch.object(shadow.subprocess, "run") as run:
                shadow.ensure_venv()

            install_calls = [call.args[0] for call in run.call_args_list if "install" in call.args[0]]
            self.assertTrue(install_calls)
            install_command = install_calls[-1]
            self.assertIn("--require-hashes", install_command)
            self.assertIn("--only-binary=:all:", install_command)
            self.assertIn(str(requirements), install_command)
            if uv_path:
                self.assertEqual(run.call_args_list[-1].args[0], [uv_path, "pip", "uninstall", "--python", str(python_path), "orjson"])

    def test_uv_core_lock_install_requires_wheels_and_hashes(self):
        self._assert_core_install_is_wheel_only("/usr/bin/uv")

    def test_pip_fallback_core_lock_install_requires_wheels_and_hashes(self):
        self._assert_core_install_is_wheel_only(None)

    def test_pip_fallback_uses_bundled_ensurepip_without_network_upgrade(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            requirements = root / "requirements.lock"
            requirements.write_text("litellm==1.111.0\n", encoding="utf-8")
            venv = root / ".venv"
            python_path = venv / ("Scripts/python.exe" if os.name == "nt" else "bin/python")

            with patch.object(shadow, "ROOT", root), \
                 patch.object(shadow, "VENV", venv), \
                 patch.object(shadow, "pybin", return_value=python_path), \
                 patch.object(shadow, "private_path_exists", return_value=True), \
                 patch.object(shadow.shutil, "which", return_value=None), \
                 patch.object(shadow.subprocess, "run") as run:
                shadow.ensure_venv()

            commands = [call.args[0] for call in run.call_args_list]
            self.assertEqual(commands[0], [str(python_path), "-m", "ensurepip", "--upgrade"])
            self.assertEqual(len(commands), 3)
            self.assertEqual(commands[2], [str(python_path), "-m", "pip", "uninstall", "--yes", "orjson"])
            self.assertNotIn("--upgrade", commands[1])
            self.assertIn("--require-hashes", commands[1])
            self.assertIn("--only-binary=:all:", commands[1])
            self.assertIn(str(requirements), commands[1])


class InstallRootResolutionTests(unittest.TestCase):
    @unittest.skipIf(os.name == "nt", "Symlink creation may require Windows Developer Mode or elevation.")
    def test_python_install_root_keeps_lexical_path_and_detects_symlink_root(self):
        with tempfile.TemporaryDirectory() as directory:
            alias = Path(directory) / "shadow-link"
            alias.symlink_to(MODULE.parents[1], target_is_directory=True)
            probe = "\n".join([
                "import runpy, sys",
                "namespace = runpy.run_path(sys.argv[1])",
                "print(namespace['ROOT'])",
                "try:",
                "    namespace['read_env']()",
                "except ValueError as error:",
                "    print('REFUSED', error)",
                "else:",
                "    raise SystemExit('symlinked install root was not refused')",
            ])
            result = subprocess.run(
                [sys.executable, "-c", probe, str(alias / "scripts" / "shadow.py")],
                text=True,
                capture_output=True,
                check=False,
            )
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            output = result.stdout.splitlines()
            self.assertEqual(Path(output[0]), alias)
            self.assertTrue(output[1].startswith("REFUSED Refusing private file access through a symbolic-link installation root."))


if __name__ == "__main__":
    unittest.main()
