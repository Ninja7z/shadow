"""Unit coverage for the cross-platform client E2E launcher."""
from __future__ import annotations

import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import client_compat_e2e as compat
import install_aider_cli as aider_installer


class ClientCommandLauncherTests(unittest.TestCase):
    def test_aider_venv_uses_windows_scripts_paths(self):
        python, scripts = aider_installer.venv_executables(Path(r"C:\runner\aider"), windows=True)
        self.assertEqual(str(python), r"C:\runner\aider\Scripts\python.exe")
        self.assertEqual(str(scripts), r"C:\runner\aider\Scripts")

    def test_aider_venv_uses_posix_bin_paths(self):
        python, scripts = aider_installer.venv_executables(Path("/runner/aider"), windows=False)
        self.assertEqual(str(python), "/runner/aider/bin/python")
        self.assertEqual(str(scripts), "/runner/aider/bin")

    def test_isolated_environment_disables_optional_telemetry_and_auto_updates(self):
        import tempfile
        from pathlib import Path

        with tempfile.TemporaryDirectory() as directory:
            env = compat.isolated_environment(Path(directory) / "client-home")
        self.assertEqual(env["OTEL_SDK_DISABLED"], "1")
        self.assertEqual(env["DISABLE_TELEMETRY"], "1")
        self.assertEqual(env["DO_NOT_TRACK"], "1")
        self.assertEqual(env["OPENCODE_DISABLE_AUTOUPDATE"], "1")
        self.assertEqual(env["CLINE_NO_AUTO_UPDATE"], "1")
        self.assertEqual(env["AIDER_ANALYTICS_DISABLE"], "1")

    @patch("client_compat_e2e.subprocess.run")
    def test_run_client_sets_pwd_to_the_isolated_workspace(self, mocked_run):
        mocked_run.return_value = compat.subprocess.CompletedProcess(
            ["mock-client"], 0, stdout=compat.MARKER, stderr=""
        )
        workspace = Path("/tmp/shadow-client-work")
        compat.run_client(
            "Mock client",
            ["mock-client", "--message", compat.MARKER],
            cwd=workspace,
            env={"HOME": "/tmp/shadow-client-home"},
        )
        kwargs = mocked_run.call_args.kwargs
        self.assertEqual(kwargs["cwd"], str(workspace))
        self.assertEqual(kwargs["env"]["PWD"], str(workspace))

    @patch("client_compat_e2e.subprocess.run")
    @patch("client_compat_e2e.os.name", "nt")
    def test_windows_npm_command_shim_uses_command_processor(self, mocked_run):
        compat.run_subprocess(
            [r"C:\\Users\\runner\\AppData\\Roaming\\npm\\cline.cmd", "--version"],
            cwd=r"C:\\work",
            env={},
            capture_output=True,
            text=True,
        )
        args, kwargs = mocked_run.call_args
        self.assertIsInstance(args[0], str)
        self.assertTrue(kwargs["shell"])

    @patch("client_compat_e2e.subprocess.run")
    @patch("client_compat_e2e.os.name", "nt")
    def test_windows_native_executable_does_not_use_shell(self, mocked_run):
        compat.run_subprocess(
            [r"C:\\Program Files\\Aider\\aider.exe", "--version"],
            cwd=r"C:\\work",
            env={},
            capture_output=True,
            text=True,
        )
        args, kwargs = mocked_run.call_args
        self.assertEqual(args[0][0], r"C:\\Program Files\\Aider\\aider.exe")
        self.assertFalse(kwargs.get("shell", False))

    @patch("client_compat_e2e.subprocess.run")
    @patch("client_compat_e2e.os.name", "posix")
    def test_posix_cli_is_executed_without_a_shell(self, mocked_run):
        compat.run_subprocess(
            ["opencode", "--version"],
            cwd="/tmp/work",
            env={},
            capture_output=True,
            text=True,
        )
        args, kwargs = mocked_run.call_args
        self.assertEqual(args[0], ["opencode", "--version"])
        self.assertFalse(kwargs.get("shell", False))


    def test_opencode_service_filename_extracts_only_expected_pid_format(self):
        self.assertEqual(
            compat.opencode_service_pid(Path("opencode-service-3468-7c488246.exe")),
            3468,
        )
        self.assertIsNone(compat.opencode_service_pid(Path("opencode-service.exe")))
        self.assertIsNone(compat.opencode_service_pid(Path("opencode-service-not-a-pid.exe")))

    def test_windows_process_cleanup_requests_all_required_access_rights(self):
        mask = compat.opencode_service_process_access_mask()
        for required in (
            compat.WINDOWS_PROCESS_TERMINATE,
            compat.WINDOWS_PROCESS_QUERY_LIMITED_INFORMATION,
            compat.WINDOWS_SYNCHRONIZE,
        ):
            self.assertEqual(mask & required, required)

    def test_cleanup_targets_only_service_binaries_in_isolated_home(self):
        with tempfile.TemporaryDirectory() as directory:
            home = Path(directory) / "isolated-home"
            service_directory = home / ".cache" / "opencode"
            service_directory.mkdir(parents=True)
            service = service_directory / "opencode-service-3468-7c488246.exe"
            service.write_bytes(b"test")
            (service_directory / "unrelated.exe").write_bytes(b"test")

            with patch.object(compat, "IS_WINDOWS", True):
                with patch.object(compat, "_stop_opencode_service_process", return_value=True) as stop:
                    compat.cleanup_opencode_service_processes(home)

        stop.assert_called_once_with(3468, service)


if __name__ == "__main__":
    unittest.main()
