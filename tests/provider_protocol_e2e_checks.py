from __future__ import annotations

import importlib.metadata
import json
import os
from pathlib import Path
import shutil
import socket
import subprocess
import tempfile
import threading
import time
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.error import HTTPError, URLError
from urllib.request import ProxyHandler, Request, build_opener

EXPECTED_LITELLM_VERSION = "1.111.0"
GATEWAY_MASTER_KEY = "sk-shadow-provider-e2e-test-only"
OPENAI_MARKER = "SHADOW_OPENAI_UPSTREAM_E2E_OK"
ANTHROPIC_MARKER = "SHADOW_ANTHROPIC_UPSTREAM_E2E_OK"


class _MockUpstreamHandler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def do_POST(self) -> None:  # noqa: N802 - BaseHTTPRequestHandler contract
        try:
            length = int(self.headers.get("Content-Length", "0"))
            if length < 0 or length > 2 * 1024 * 1024:
                self._send_json(413, {"error": "request too large"})
                return
            payload = json.loads(self.rfile.read(length) or b"{}")
        except (ValueError, json.JSONDecodeError):
            self._send_json(400, {"error": "invalid JSON"})
            return

        path = self.path.split("?", 1)[0]
        self.server.records.append({  # type: ignore[attr-defined]
            "path": path,
            "model": payload.get("model"),
            "has_bearer": self.headers.get("Authorization", "").startswith("Bearer "),
            "has_x_api_key": bool(self.headers.get("x-api-key")),
            "has_anthropic_version": bool(self.headers.get("anthropic-version")),
            "stream": payload.get("stream", False),
        })

        if path.endswith("/responses"):
            response = {
                "id": "resp_shadow_e2e_mock",
                "object": "response",
                "created_at": int(time.time()),
                "status": "completed",
                "model": "mock-openai",
                "output": [{
                    "id": "msg_shadow_e2e_response",
                    "type": "message",
                    "status": "completed",
                    "role": "assistant",
                    "content": [{
                        "type": "output_text",
                        "annotations": [],
                        "text": OPENAI_MARKER,
                    }],
                }],
                "usage": {
                    "input_tokens": 11,
                    "input_tokens_details": {"cached_tokens": 0},
                    "output_tokens": 6,
                    "output_tokens_details": {"reasoning_tokens": 0},
                    "total_tokens": 17,
                },
            }
        elif path.endswith("/messages"):
            response = {
                "id": "msg_shadow_e2e_mock",
                "type": "message",
                "role": "assistant",
                "model": "mock-anthropic",
                "content": [{"type": "text", "text": ANTHROPIC_MARKER}],
                "stop_reason": "end_turn",
                "stop_sequence": None,
                "usage": {"input_tokens": 11, "output_tokens": 6},
            }
        elif path.endswith("/chat/completions"):
            response = {
                "id": "chatcmpl_shadow_e2e_mock",
                "object": "chat.completion",
                "created": int(time.time()),
                "model": "mock-openai",
                "choices": [{
                    "index": 0,
                    "message": {"role": "assistant", "content": OPENAI_MARKER},
                    "finish_reason": "stop",
                }],
                "usage": {"prompt_tokens": 11, "completion_tokens": 6, "total_tokens": 17},
            }
        else:
            self._send_json(404, {"error": "unexpected mock upstream path"})
            return
        self._send_json(200, response)

    def _send_json(self, status: int, payload: dict) -> None:
        body = json.dumps(payload, separators=(",", ":")).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Connection", "close")
        self.end_headers()
        self.wfile.write(body)
        self.wfile.flush()
        self.close_connection = True

    def log_message(self, _format: str, *args: object) -> None:
        return


class ProviderProtocolEndToEndTests(unittest.TestCase):
    def setUp(self) -> None:
        versions = {
            name: importlib.metadata.version(name)
            for name in ("litellm", "litellm-proxy")
        }
        self.assertEqual(
            versions,
            {"litellm": EXPECTED_LITELLM_VERSION, "litellm-proxy": EXPECTED_LITELLM_VERSION},
            "Run this test inside the repository's exact hash-locked Python environment.",
        )

        executable = os.environ.get("SHADOW_LITELLM_EXECUTABLE") or shutil.which("litellm")
        self.assertTrue(executable, "LiteLLM CLI was not found on PATH.")
        self.litellm_executable = str(Path(executable).resolve())
        self.temp = tempfile.TemporaryDirectory(prefix="shadow-provider-protocol-e2e-")
        self.root = Path(self.temp.name)
        (self.root / "home").mkdir(mode=0o700)
        self.gateway_process: subprocess.Popen | None = None
        self.http = build_opener(ProxyHandler({}))  # Always bypass environment proxies for loopback tests.
        self.gateway_log = (self.root / "litellm.log").open("w", encoding="utf-8")
        self.addCleanup(self._cleanup)

        self.mock_server = ThreadingHTTPServer(("127.0.0.1", 0), _MockUpstreamHandler)
        self.mock_server.daemon_threads = True
        self.mock_server.records = []  # type: ignore[attr-defined]
        self.mock_thread = threading.Thread(target=self.mock_server.serve_forever, daemon=True)
        self.mock_thread.start()
        self.mock_base = f"http://127.0.0.1:{self.mock_server.server_address[1]}"

        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as probe:
            probe.bind(("127.0.0.1", 0))
            self.gateway_port = probe.getsockname()[1]
        self.gateway_base = f"http://127.0.0.1:{self.gateway_port}"

        config = {
            "model_list": [
                {
                    "model_name": "router-openai-mock",
                    "litellm_params": {
                        "model": "openai/mock-openai",
                        "api_base": self.mock_base + "/v1",
                        "api_key": "shadow-openai-upstream-test-only",
                    },
                },
                {
                    "model_name": "router-anthropic-mock",
                    "litellm_params": {
                        "model": "anthropic/mock-anthropic",
                        "api_base": self.mock_base,
                        "api_key": "shadow-anthropic-upstream-test-only",
                    },
                },
            ],
            "litellm_settings": {"drop_params": True},
            "general_settings": {"master_key": GATEWAY_MASTER_KEY},
        }
        config_path = self.root / "litellm.yaml"
        # JSON is a valid YAML subset and avoids another test-only dependency.
        config_path.write_text(json.dumps(config, indent=2), encoding="utf-8")

        # Do not inherit provider credentials or user LiteLLM configuration into
        # this disposable process. Only local loopback traffic is needed.
        child_env = {
            "PATH": os.environ.get("PATH", "/usr/bin:/bin"),
            "HOME": str(self.root / "home"),
            "PYTHONUNBUFFERED": "1",
            "LITELLM_TELEMETRY_DISABLED": "true",
            "NO_PROXY": "127.0.0.1,localhost",
            "no_proxy": "127.0.0.1,localhost",
            "HTTP_PROXY": "http://127.0.0.1:9",
            "HTTPS_PROXY": "http://127.0.0.1:9",
            "ALL_PROXY": "http://127.0.0.1:9",
            "http_proxy": "http://127.0.0.1:9",
            "https_proxy": "http://127.0.0.1:9",
            "all_proxy": "http://127.0.0.1:9",
        }
        for key in ("LANG", "LC_ALL", "TMPDIR", "TEMP", "SystemRoot"):
            if key in os.environ:
                child_env[key] = os.environ[key]
        self.gateway_process = subprocess.Popen(
            [self.litellm_executable, "--config", str(config_path), "--host", "127.0.0.1", "--port", str(self.gateway_port)],
            cwd=self.root,
            env=child_env,
            stdout=self.gateway_log,
            stderr=subprocess.STDOUT,
        )
        self._wait_for_gateway()

    def _wait_for_gateway(self) -> None:
        deadline = time.monotonic() + 45
        health_url = self.gateway_base + "/health/liveliness"
        last_error = "not started"
        while time.monotonic() < deadline:
            if self.gateway_process and self.gateway_process.poll() is not None:
                self.gateway_log.flush()
                details = (self.root / "litellm.log").read_text(encoding="utf-8", errors="replace")[-8000:]
                self.fail(f"LiteLLM exited during startup ({self.gateway_process.returncode}).\n{details}")
            try:
                with self.http.open(health_url, timeout=1) as response:
                    if response.status == 200:
                        return
            except (OSError, URLError) as error:
                last_error = str(error)
            time.sleep(0.25)
        self.gateway_log.flush()
        details = (self.root / "litellm.log").read_text(encoding="utf-8", errors="replace")[-8000:]
        self.fail(f"LiteLLM did not become healthy: {last_error}\n{details}")

    def _post(self, path: str, payload: dict, headers: dict) -> dict:
        request = Request(
            self.gateway_base + path,
            data=json.dumps(payload).encode("utf-8"),
            headers={"Content-Type": "application/json", **headers},
            method="POST",
        )
        try:
            with self.http.open(request, timeout=30) as response:
                self.assertEqual(response.status, 200)
                return json.loads(response.read())
        except HTTPError as error:
            body = error.read().decode("utf-8", errors="replace")
            self.fail(f"Gateway returned HTTP {error.code} for {path}: {body[:2000]}")
        except (OSError, URLError) as error:
            self.fail(f"Gateway request failed for {path}: {error}")
        raise AssertionError("unreachable")

    def _openai_chat(self, alias: str) -> dict:
        return self._post(
            "/v1/chat/completions",
            {
                "model": alias,
                "messages": [{"role": "user", "content": "Return the upstream marker."}],
                "max_tokens": 64,
                "stream": False,
            },
            {"Authorization": f"Bearer {GATEWAY_MASTER_KEY}"},
        )

    def _anthropic_messages(self, alias: str) -> dict:
        return self._post(
            "/v1/messages",
            {
                "model": alias,
                "messages": [{"role": "user", "content": "Return the upstream marker."}],
                "max_tokens": 64,
            },
            {"x-api-key": GATEWAY_MASTER_KEY, "anthropic-version": "2023-06-01"},
        )

    def test_openai_and_anthropic_protocols_bridge_to_both_upstream_adapters(self) -> None:
        cases = [
            ("OpenAI client to OpenAI upstream", self._openai_chat, "router-openai-mock", OPENAI_MARKER,
             lambda data: data["choices"][0]["message"]["content"]),
            ("Anthropic client to Anthropic upstream", self._anthropic_messages, "router-anthropic-mock", ANTHROPIC_MARKER,
             lambda data: data["content"][0]["text"]),
            ("OpenAI client to Anthropic upstream", self._openai_chat, "router-anthropic-mock", ANTHROPIC_MARKER,
             lambda data: data["choices"][0]["message"]["content"]),
            ("Anthropic client to OpenAI Responses upstream", self._anthropic_messages, "router-openai-mock", OPENAI_MARKER,
             lambda data: data["content"][0]["text"]),
        ]
        for label, client, alias, marker, extract in cases:
            with self.subTest(case=label):
                response = client(alias)
                self.assertIn(marker, extract(response))

        records = self.mock_server.records  # type: ignore[attr-defined]
        expected = [
            ("/v1/chat/completions", "mock-openai", True, False, False),
            ("/v1/messages", "mock-anthropic", False, True, True),
            ("/v1/messages", "mock-anthropic", False, True, True),
            ("/v1/responses", "mock-openai", True, False, False),
        ]
        self.assertEqual(len(records), len(expected), f"Unexpected upstream request count: {records!r}")
        for actual, (path, model, bearer, api_key, version_header) in zip(records, expected):
            with self.subTest(upstream_path=path, model=model):
                self.assertEqual(actual["path"], path)
                self.assertEqual(actual["model"], model)
                self.assertEqual(actual["has_bearer"], bearer)
                self.assertEqual(actual["has_x_api_key"], api_key)
                self.assertEqual(actual["has_anthropic_version"], version_header)
                self.assertFalse(actual["stream"])

    def _cleanup(self) -> None:
        if self.gateway_process and self.gateway_process.poll() is None:
            self.gateway_process.terminate()
            try:
                self.gateway_process.wait(timeout=8)
            except subprocess.TimeoutExpired:
                self.gateway_process.kill()
                self.gateway_process.wait(timeout=5)
        if hasattr(self, "gateway_log"):
            self.gateway_log.close()
        if hasattr(self, "mock_server"):
            self.mock_server.shutdown()
            self.mock_server.server_close()
        if hasattr(self, "mock_thread"):
            self.mock_thread.join(timeout=3)
        if hasattr(self, "temp"):
            self.temp.cleanup()


if __name__ == "__main__":
    unittest.main(verbosity=2)
