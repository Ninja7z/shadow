#!/usr/bin/env python3
"""Cross-platform CLI client smoke tests against a deterministic local API mock.

This verifies client configuration, authentication headers, model IDs, HTTP
protocols, streaming and Cline's terminal tool-completion handshake. It does
not claim live-provider or model-quality coverage; real local-Qwen tool loops
are tracked separately in the 0.3.0 release evidence.
"""
from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any

MARKER = "CLIENT_E2E_OK"
MODEL = "shadow-local"
DUMMY_KEY = "shadow-client-e2e-dummy-key"
IS_WINDOWS = os.name == "nt"
WINDOWS_PROCESS_TERMINATE = 0x0001
WINDOWS_PROCESS_QUERY_LIMITED_INFORMATION = 0x1000
WINDOWS_SYNCHRONIZE = 0x00100000


def opencode_service_process_access_mask() -> int:
    """Rights needed to verify, terminate and wait for the isolated helper."""
    return (
        WINDOWS_PROCESS_TERMINATE
        | WINDOWS_PROCESS_QUERY_LIMITED_INFORMATION
        | WINDOWS_SYNCHRONIZE
    )


class MockAPIHandler(BaseHTTPRequestHandler):
    server: "MockAPIServer"

    def log_message(self, _format: str, *args: Any) -> None:
        return

    def _write_json(self, body: dict[str, Any]) -> None:
        encoded = json.dumps(body).encode("utf-8")
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(encoded)))
        self.end_headers()
        self.wfile.write(encoded)

    def _write_sse(self, frames: list[dict[str, Any]]) -> None:
        payload = "".join(f"data: {json.dumps(frame)}\n\n" for frame in frames)
        encoded = (payload + "data: [DONE]\n\n").encode("utf-8")
        self.send_response(200)
        self.send_header("Content-Type", "text/event-stream")
        self.send_header("Cache-Control", "no-cache")
        self.send_header("Content-Length", str(len(encoded)))
        self.end_headers()
        self.wfile.write(encoded)
        self.wfile.flush()

    def do_GET(self) -> None:
        self._write_json(
            {
                "object": "list",
                "data": [
                    {
                        "id": MODEL,
                        "object": "model",
                        "created": 0,
                        "owned_by": "shadow-e2e",
                    }
                ],
            }
        )

    def do_POST(self) -> None:
        try:
            size = int(self.headers.get("Content-Length", "0"))
            request = json.loads(self.rfile.read(size) or b"{}")
        except (ValueError, json.JSONDecodeError):
            self.send_error(400, "invalid JSON request")
            return

        path = self.path.split("?", 1)[0]
        model = request.get("model")
        tools = request.get("tools") or []
        tool_names = []
        for tool in tools:
            function = tool.get("function") or {}
            name = function.get("name") or tool.get("name")
            if name:
                tool_names.append(name)

        auth_header = self.headers.get("Authorization", "")
        api_key_header = self.headers.get("x-api-key", "")
        authorized = auth_header == f"Bearer {DUMMY_KEY}" or api_key_header == DUMMY_KEY
        self.server.received.append(
            {
                "path": path,
                "model": model,
                "stream": bool(request.get("stream")),
                "tool_names": tool_names,
                "authorized": authorized,
            }
        )

        if not authorized:
            self._write_json(
                {"error": {"message": "missing or invalid test API key", "type": "authentication_error"}}
            )
            return
        if path.endswith("/messages"):
            self._handle_anthropic(request, model)
        elif path.endswith("/chat/completions"):
            self._handle_openai(request, model)
        else:
            self.send_error(404, f"unsupported test endpoint: {path}")

    def _handle_openai(self, request: dict[str, Any], model: str | None) -> None:
        now = int(time.time())
        # Cline's terminal agent is complete only after its submit_and_exit
        # tool is called. Exercise that loop rather than returning text alone.
        function_tools = [
            (tool.get("function") or {})
            for tool in request.get("tools", [])
            if (tool.get("function") or {}).get("name") == "submit_and_exit"
        ]
        if function_tools:
            arguments = {
                "summary": f"{MARKER}: the mocked submit_and_exit tool was called and verified.",
                "verified": True,
            }
            frames = [
                {
                    "id": "chatcmpl-tool",
                    "object": "chat.completion.chunk",
                    "created": now,
                    "model": model or MODEL,
                    "choices": [
                        {
                            "index": 0,
                            "delta": {
                                "role": "assistant",
                                "tool_calls": [
                                    {
                                        "index": 0,
                                        "id": "call_submit_and_exit",
                                        "type": "function",
                                        "function": {
                                            "name": "submit_and_exit",
                                            "arguments": json.dumps(arguments),
                                        },
                                    }
                                ],
                            },
                            "finish_reason": None,
                        }
                    ],
                },
                {
                    "id": "chatcmpl-tool",
                    "object": "chat.completion.chunk",
                    "created": now,
                    "model": model or MODEL,
                    "choices": [{"index": 0, "delta": {}, "finish_reason": "tool_calls"}],
                },
            ]
            self._write_sse(frames)
            return

        if request.get("stream"):
            frames = [
                {
                    "id": "chatcmpl-text",
                    "object": "chat.completion.chunk",
                    "created": now,
                    "model": model or MODEL,
                    "choices": [
                        {
                            "index": 0,
                            "delta": {"role": "assistant", "content": MARKER},
                            "finish_reason": None,
                        }
                    ],
                },
                {
                    "id": "chatcmpl-text",
                    "object": "chat.completion.chunk",
                    "created": now,
                    "model": model or MODEL,
                    "choices": [{"index": 0, "delta": {}, "finish_reason": "stop"}],
                },
            ]
            self._write_sse(frames)
        else:
            self._write_json(
                {
                    "id": "chatcmpl-text",
                    "object": "chat.completion",
                    "created": now,
                    "model": model or MODEL,
                    "choices": [
                        {
                            "index": 0,
                            "message": {"role": "assistant", "content": MARKER},
                            "finish_reason": "stop",
                        }
                    ],
                    "usage": {"prompt_tokens": 12, "completion_tokens": 3, "total_tokens": 15},
                }
            )

    def _handle_anthropic(self, request: dict[str, Any], model: str | None) -> None:
        self._write_json(
            {
                "id": "msg-client-e2e",
                "type": "message",
                "role": "assistant",
                "model": model or MODEL,
                "content": [{"type": "text", "text": MARKER}],
                "stop_reason": "end_turn",
                "stop_sequence": None,
                "usage": {"input_tokens": 12, "output_tokens": 3},
            }
        )


class MockAPIServer(ThreadingHTTPServer):
    daemon_threads = True

    def __init__(self) -> None:
        self.received: list[dict[str, Any]] = []
        super().__init__(("127.0.0.1", 0), MockAPIHandler)


class ClientCompatibilityError(RuntimeError):
    pass


def isolated_environment(root: Path) -> dict[str, str]:
    env = os.environ.copy()
    home = root / "home"
    home.mkdir(parents=True, exist_ok=True)
    # Keep this test from reading or modifying any maintainer client settings.
    env.update(
        {
            "HOME": str(home),
            "XDG_CONFIG_HOME": str(home / ".config"),
            "FORCE_NO_TTY": "1",
            "CONTINUE_CLI_DISABLE_COMMIT_SIGNATURE": "1",
            "AIDER_SHOW_RELEASE_NOTES": "0",
            "AIDER_ANALYTICS_DISABLE": "1",
            "CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC": "1",
            "OPENCODE_DISABLE_AUTOUPDATE": "1",
            # Keep the pinned Cline version and stop its background npm updater
            # from touching the isolated cache and workspace after the test exits.
            "CLINE_NO_AUTO_UPDATE": "1",
            "OTEL_SDK_DISABLED": "1",
            "DO_NOT_TRACK": "1",
            "DISABLE_TELEMETRY": "1",
            "DISABLE_ERROR_REPORTING": "1",
        }
    )
    if os.name == "nt":
        env.update(
            {
                "USERPROFILE": str(home),
                "APPDATA": str(home / "AppData" / "Roaming"),
                "LOCALAPPDATA": str(home / "AppData" / "Local"),
            }
        )
    else:
        # Do not inject Windows-only path variables into POSIX clients; some
        # runtimes choose their config roots based on their presence alone.
        for key in ("USERPROFILE", "APPDATA", "LOCALAPPDATA"):
            env.pop(key, None)
    return env


def executable(name: str) -> str:
    path = shutil.which(name)
    if not path:
        raise ClientCompatibilityError(f"Required client executable not found on PATH: {name}")
    return path


def run_subprocess(command: list[str], **kwargs: Any) -> subprocess.CompletedProcess[str]:
    """Run native executables and npm .cmd shims consistently on Windows."""
    use_windows_shell = os.name == "nt" and command[0].lower().endswith((".cmd", ".bat"))
    if use_windows_shell:
        return subprocess.run(subprocess.list2cmdline(command), shell=True, **kwargs)
    return subprocess.run(command, **kwargs)


def run_client(
    label: str,
    command: list[str],
    *,
    cwd: Path,
    env: dict[str, str],
    expected_marker: str = MARKER,
    timeout: int = 120,
) -> str:
    command_env = env.copy()
    # A subprocess cwd does not rewrite PWD. Some CLIs (notably OpenCode)
    # trust PWD when resolving the active project, so keep both in sync.
    command_env["PWD"] = str(cwd)
    result = run_subprocess(
        command,
        cwd=str(cwd),
        env=command_env,
        capture_output=True,
        text=True,
        errors="replace",
        timeout=timeout,
        check=False,
    )
    combined = (result.stdout or "") + "\n" + (result.stderr or "")
    if result.returncode != 0:
        raise ClientCompatibilityError(
            f"{label} exited {result.returncode}.\n"
            f"stdout tail:\n{(result.stdout or '')[-2500:]}\n"
            f"stderr tail:\n{(result.stderr or '')[-2500:]}"
        )
    if expected_marker not in combined:
        raise ClientCompatibilityError(
            f"{label} exited successfully but did not return {expected_marker!r}.\n"
            f"stdout tail:\n{(result.stdout or '')[-2500:]}\n"
            f"stderr tail:\n{(result.stderr or '')[-2500:]}"
        )
    return combined




def opencode_service_pid(executable_path: Path) -> int | None:
    """Return the PID encoded in an OpenCode service executable filename."""
    match = re.fullmatch(r"opencode-service-(\d+)-[0-9a-f]+\.exe", executable_path.name, re.IGNORECASE)
    return int(match.group(1)) if match else None


def _stop_opencode_service_process(pid: int, expected_executable: Path) -> bool:
    """Stop a service only when the PID still points at this isolated executable."""
    if not IS_WINDOWS:
        return False

    import ctypes
    from ctypes import wintypes

    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    process = kernel32.OpenProcess
    process.argtypes = (wintypes.DWORD, wintypes.BOOL, wintypes.DWORD)
    process.restype = wintypes.HANDLE

    handle = process(opencode_service_process_access_mask(), False, pid)
    if not handle:
        # The helper may already have exited between the CLI return and cleanup.
        if ctypes.get_last_error() in (87, 1168):  # ERROR_INVALID_PARAMETER / ERROR_NOT_FOUND
            return False
        raise ClientCompatibilityError(
            f"Could not inspect the isolated OpenCode service process {pid} "
            f"(WinError {ctypes.get_last_error()})"
        )

    try:
        image_path = kernel32.QueryFullProcessImageNameW
        image_path.argtypes = (
            wintypes.HANDLE,
            wintypes.DWORD,
            wintypes.LPWSTR,
            ctypes.POINTER(wintypes.DWORD),
        )
        image_path.restype = wintypes.BOOL
        buffer = ctypes.create_unicode_buffer(32768)
        size = wintypes.DWORD(len(buffer))
        if not image_path(handle, 0, buffer, ctypes.byref(size)):
            raise ClientCompatibilityError(
                f"Could not resolve the image path for isolated OpenCode service {pid} "
                f"(WinError {ctypes.get_last_error()})"
            )

        # samefile handles Windows case folding and short (8.3) path aliases.
        try:
            matches = os.path.samefile(buffer.value, str(expected_executable))
        except OSError as exc:
            raise ClientCompatibilityError(
                f"Could not verify the isolated OpenCode service executable for PID {pid}: {exc}"
            ) from exc
        if not matches:
            # Never terminate a process merely because its PID was reused.
            return False

        terminate = kernel32.TerminateProcess
        terminate.argtypes = (wintypes.HANDLE, wintypes.UINT)
        terminate.restype = wintypes.BOOL
        wait = kernel32.WaitForSingleObject
        wait.argtypes = (wintypes.HANDLE, wintypes.DWORD)
        wait.restype = wintypes.DWORD

        if not terminate(handle, 1) and wait(handle, 0) != 0:
            raise ClientCompatibilityError(
                f"Could not stop the isolated OpenCode service process {pid} "
                f"(WinError {ctypes.get_last_error()})"
            )
        if wait(handle, 5000) != 0:
            raise ClientCompatibilityError(f"OpenCode service process {pid} did not exit during cleanup")
        return True
    finally:
        kernel32.CloseHandle(handle)


def cleanup_opencode_service_processes(home: Path) -> None:
    """Stop only OpenCode service binaries created beneath this test's isolated HOME."""
    if not IS_WINDOWS:
        return
    service_directory = home / ".cache" / "opencode"
    if not service_directory.is_dir():
        return
    for service_executable in service_directory.glob("opencode-service-*-*.exe"):
        pid = opencode_service_pid(service_executable)
        if pid is not None and _stop_opencode_service_process(pid, service_executable):
            print(f"PASS OpenCode helper process {pid} stopped before temporary-directory cleanup")


def check_request(
    server: MockAPIServer,
    label: str,
    expected_path: str,
    *,
    require_tool: str | None = None,
    start_index: int = 0,
) -> None:
    candidates = [item for item in server.received[start_index:] if item["path"].startswith(expected_path)]
    if not candidates:
        raise ClientCompatibilityError(f"{label} did not call {expected_path}; observed {server.received!r}")
    if not any(item["model"] == MODEL for item in candidates):
        raise ClientCompatibilityError(f"{label} did not preserve model alias {MODEL!r}: {candidates!r}")
    if not all(item["authorized"] for item in candidates):
        raise ClientCompatibilityError(f"{label} did not send the configured test API key")
    if require_tool and not any(require_tool in item["tool_names"] for item in candidates):
        raise ClientCompatibilityError(f"{label} did not advertise required tool {require_tool!r}")
    print(f"PASS {label}: {expected_path}, model={MODEL}, requests={len(candidates)}")


def run_opencode(server: MockAPIServer, root: Path, base_url: str) -> None:
    work = root / "opencode-work"
    work.mkdir()
    config = {
        "$schema": "https://opencode.ai/config.json",
        "model": "shadow/shadow-local",
        "providers": {
            "shadow": {
                "name": "Shadow Gateway E2E",
                "env": ["SHADOW_TEST_KEY"],
                "package": "@opencode/ai/providers/openai-compatible",
                "settings": {"baseURL": base_url + "/v1"},
                "models": {
                    MODEL: {"name": "Shadow Local", "limit": {"context": 8192, "output": 1024}}
                },
            }
        },
    }
    (work / "opencode.json").write_text(json.dumps(config), encoding="utf-8")
    env = isolated_environment(root / "opencode-env")
    env["SHADOW_TEST_KEY"] = DUMMY_KEY
    opencode = executable("opencode")
    opencode_env = env.copy()
    opencode_env["PWD"] = str(work)
    try:
        models = run_subprocess(
            [opencode, "models"], cwd=str(work), env=opencode_env,
            capture_output=True, text=True, errors="replace", timeout=30, check=True,
        )
        if f"shadow/{MODEL}" not in models.stdout:
            raise ClientCompatibilityError(f"OpenCode did not register the project model: {models.stdout[-2000:]}")
        # --standalone avoids attaching to the maintainer's daemon. OpenCode
        # still leaves a per-HOME helper process on Windows, so stop that
        # exact isolated executable before TemporaryDirectory removes its files.
        request_start = len(server.received)
        run_client(
            "OpenCode",
            [opencode, "run", "--standalone", "--model", f"shadow/{MODEL}", "--format", "json", f"Reply with exactly {MARKER} and nothing else."],
            cwd=work,
            env=env,
        )
        check_request(server, "OpenCode", "/v1/chat/completions", start_index=request_start)
    finally:
        cleanup_opencode_service_processes(Path(env["HOME"]))


def run_claude(server: MockAPIServer, root: Path, base_url: str) -> None:
    work = root / "claude-work"
    config_dir = root / "claude-config"
    work.mkdir()
    config_dir.mkdir()
    env = isolated_environment(root / "claude-env")
    env.update(
        {
            "CLAUDE_CONFIG_DIR": str(config_dir),
            "ANTHROPIC_BASE_URL": base_url,
            "ANTHROPIC_AUTH_TOKEN": DUMMY_KEY,
            "ANTHROPIC_CUSTOM_MODEL_OPTION": MODEL,
            "ANTHROPIC_DEFAULT_SONNET_MODEL": MODEL,
            "ANTHROPIC_MODEL": "sonnet",
            "ANTHROPIC_API_KEY": "",
        }
    )
    request_start = len(server.received)
    run_client(
        "Claude Code",
        [
            executable("claude"),
            "-p",
            "--bare",
            "--no-session-persistence",
            "--model",
            "sonnet",
            "--output-format",
            "text",
            "--max-turns",
            "1",
            "--permission-mode",
            "plan",
            "--permission-prompts",
            "none",
            f"Reply with exactly {MARKER} and nothing else.",
        ],
        cwd=work,
        env=env,
    )
    check_request(server, "Claude Code", "/v1/messages", start_index=request_start)


def run_cline(server: MockAPIServer, root: Path, base_url: str) -> None:
    work = root / "cline-work"
    config = root / "cline-config"
    data = root / "cline-data"
    for path in (work, config, data):
        path.mkdir()
    env = isolated_environment(root / "cline-env")
    cline = executable("cline")
    auth_env = env.copy()
    auth_env["PWD"] = str(work)
    run_subprocess(
        [
            cline,
            "auth",
            "--provider",
            "openai",
            "--apikey",
            DUMMY_KEY,
            "--modelid",
            MODEL,
            "--baseurl",
            base_url + "/v1",
            "--config",
            str(config),
            "--data-dir",
            str(data),
        ],
        cwd=str(work),
        env=auth_env,
        capture_output=True,
        text=True,
        errors="replace",
        timeout=30,
        check=True,
    )
    request_start = len(server.received)
    output = run_client(
        "Cline CLI",
        [
            cline,
            "--cwd",
            str(work),
            "--config",
            str(config),
            "--data-dir",
            str(data),
            "--provider",
            "openai",
            "--key",
            DUMMY_KEY,
            "--model",
            MODEL,
            "--timeout",
            "30",
            "--json",
            "Complete this task by submitting the final result CLIENT_E2E_OK. Do not make file changes.",
        ],
        cwd=work,
        env=env,
    )
    if "Submission recorded (verified)" not in output:
        raise ClientCompatibilityError("Cline did not complete through submit_and_exit")
    check_request(server, "Cline CLI", "/v1/chat/completions", require_tool="submit_and_exit", start_index=request_start)


def run_continue(server: MockAPIServer, root: Path, base_url: str) -> None:
    work = root / "continue-work"
    work.mkdir()
    config = root / "continue-config.yaml"
    config.write_text(
        "\n".join(
            [
                "name: Shadow Gateway E2E",
                "version: 0.0.1",
                "schema: v1",
                "models:",
                "  - name: Shadow Local",
                "    provider: openai",
                f"    model: {MODEL}",
                f"    apiBase: {base_url}/v1",
                f"    apiKey: {DUMMY_KEY}",
                "    capabilities:",
                "      - tool_use",
                "    roles:",
                "      - chat",
                "      - edit",
                "      - apply",
            ]
        )
        + "\n",
        encoding="utf-8",
    )
    env = isolated_environment(root / "continue-env")
    request_start = len(server.received)
    run_client(
        "Continue CLI",
        [executable("cn"), "--config", str(config), "-p", "--format", "json", "--silent", f"Reply with exactly {MARKER} and nothing else."],
        cwd=work,
        env=env,
    )
    check_request(server, "Continue CLI", "/v1/chat/completions", start_index=request_start)


def run_aider(server: MockAPIServer, root: Path, base_url: str) -> None:
    work = root / "aider-work"
    work.mkdir()
    env = isolated_environment(root / "aider-env")
    env.update(
        {
            "OPENAI_API_BASE": base_url + "/v1",
            "OPENAI_API_KEY": DUMMY_KEY,
            "AIDER_SHOW_RELEASE_NOTES": "0",
            "AIDER_ANALYTICS_DISABLE": "1",
        }
    )
    request_start = len(server.received)
    run_client(
        "Aider",
        [
            executable("aider"),
            "--model",
            f"openai/{MODEL}",
            "--no-git",
            "--no-auto-commits",
            "--no-browser",
            "--no-pretty",
            "--no-show-model-warnings",
            "--no-check-model-accepts-settings",
            "--no-check-update",
            "--no-show-release-notes",
            "--analytics-disable",
            "--message",
            f"Reply with exactly {MARKER} and nothing else.",
            "--exit",
        ],
        cwd=work,
        env=env,
    )
    check_request(server, "Aider", "/v1/chat/completions", start_index=request_start)


def main() -> int:
    required = ("opencode", "claude", "cline", "cn", "aider")
    missing = [name for name in required if not shutil.which(name)]
    if missing:
        raise ClientCompatibilityError("Missing client executables: " + ", ".join(missing))

    server = MockAPIServer()
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    base_url = f"http://127.0.0.1:{server.server_port}"
    print(f"Local deterministic API mock: {base_url}")

    try:
        with tempfile.TemporaryDirectory(prefix="shadow-client-compat-") as directory:
            root = Path(directory)
            run_opencode(server, root, base_url)
            run_claude(server, root, base_url)
            run_cline(server, root, base_url)
            run_continue(server, root, base_url)
            run_aider(server, root, base_url)

        required_routes = {"/v1/chat/completions", "/v1/messages"}
        observed = {item["path"] for item in server.received}
        if not required_routes.issubset(observed):
            raise ClientCompatibilityError(f"Missing protocol route coverage: {required_routes - observed}")
        if len(server.received) < 5:
            raise ClientCompatibilityError(f"Expected at least 5 authenticated client requests, got {len(server.received)}")
        print(f"PASS all 5 clients: {len(server.received)} authenticated request(s), OpenAI Chat Completions + Anthropic Messages")
        return 0
    finally:
        server.shutdown()
        server.server_close()


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except ClientCompatibilityError as exc:
        print(f"CLIENT E2E FAILED: {exc}", file=sys.stderr)
        raise SystemExit(1)
