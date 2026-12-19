from __future__ import annotations

import importlib.metadata
import http.client
import json
import os
import sys
from pathlib import Path
import socket
import subprocess
import tempfile
import threading
import time
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.error import HTTPError, URLError
from urllib.request import ProxyHandler, Request, build_opener

EXPECTED_LITELLM_VERSION = "1.114.1"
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
            "has_tools": bool(payload.get("tools")),
            "stream": payload.get("stream", False),
        })

        if payload.get("stream") and path.endswith("/chat/completions"):
            self._send_sse(
                [
                    (None, {"id": "chatcmpl_shadow_stream", "object": "chat.completion.chunk", "created": int(time.time()), "model": "mock-openai", "choices": [{"index": 0, "delta": {"role": "assistant", "tool_calls": [{"index": 0, "id": "call_shadow_stream", "type": "function", "function": {"name": "get_weather", "arguments": "{\"city\":"}}]}, "finish_reason": None}]}),
                    (None, {"id": "chatcmpl_shadow_stream", "object": "chat.completion.chunk", "created": int(time.time()), "model": "mock-openai", "choices": [{"index": 0, "delta": {"tool_calls": [{"index": 0, "function": {"arguments": "\"Lisbon\"}"}}]}, "finish_reason": None}]}),
                    (None, {"id": "chatcmpl_shadow_stream", "object": "chat.completion.chunk", "created": int(time.time()), "model": "mock-openai", "choices": [{"index": 0, "delta": {}, "finish_reason": "tool_calls"}]}),
                    (None, "[DONE]"),
                ]
            )
            return
        if payload.get("stream") and path.endswith("/messages"):
            self._send_sse(
                [
                    ("message_start", {"type": "message_start", "message": {"id": "msg_shadow_stream", "type": "message", "role": "assistant", "model": "mock-anthropic", "content": [], "stop_reason": None, "stop_sequence": None, "usage": {"input_tokens": 11, "output_tokens": 1}}}),
                    ("content_block_start", {"type": "content_block_start", "index": 0, "content_block": {"type": "tool_use", "id": "toolu_shadow_stream", "name": "get_weather", "input": {}}}),
                    ("content_block_delta", {"type": "content_block_delta", "index": 0, "delta": {"type": "input_json_delta", "partial_json": "{\"city\":"}}),
                    ("content_block_delta", {"type": "content_block_delta", "index": 0, "delta": {"type": "input_json_delta", "partial_json": "\"Lisbon\"}"}}),
                    ("content_block_stop", {"type": "content_block_stop", "index": 0}),
                    ("message_delta", {"type": "message_delta", "delta": {"stop_reason": "tool_use", "stop_sequence": None}, "usage": {"output_tokens": 6}}),
                    ("message_stop", {"type": "message_stop"}),
                ]
            )
            return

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

    def _send_sse(self, events: list[tuple[str | None, dict | str]]) -> None:
        chunks: list[str] = []
        for event_name, payload in events:
            if event_name:
                chunks.append(f"event: {event_name}\n")
            data = payload if isinstance(payload, str) else json.dumps(payload, separators=(",", ":"))
            chunks.append(f"data: {data}\n\n")
        body = "".join(chunks).encode("utf-8")
        self.send_response(200)
        self.send_header("Content-Type", "text/event-stream")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-cache")
        self.send_header("Connection", "close")
        self.end_headers()
        self.wfile.write(body)
        self.wfile.flush()
        self.close_connection = True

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
    def test_runtime_excludes_vulnerable_orjson_distribution(self) -> None:
        with self.assertRaises(importlib.metadata.PackageNotFoundError):
            importlib.metadata.version("orjson")
        self.assertEqual(importlib.metadata.version("meteorjson"), "3.13.0")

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

        self.shadow_python = os.environ.get("SHADOW_PYTHON") or sys.executable
        default_runner = Path(__file__).resolve().parents[1] / "scripts" / "shadow_litellm.py"
        self.shadow_runner = str(Path(os.environ.get("SHADOW_LITELLM_RUNNER", default_runner)).resolve())
        self.assertTrue(Path(self.shadow_python).is_file(), "Shadow Python runtime was not found.")
        self.assertTrue(Path(self.shadow_runner).is_file(), "Shadow's ASGI LiteLLM runner was not found.")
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
            [self.shadow_python, self.shadow_runner, "--config", str(config_path), "--host", "127.0.0.1", "--port", str(self.gateway_port)],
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

    def _post_stream(self, path: str, payload: dict, headers: dict) -> tuple[str, str]:
        request = Request(
            self.gateway_base + path,
            data=json.dumps(payload).encode("utf-8"),
            headers={"Content-Type": "application/json", "Accept": "text/event-stream", **headers},
            method="POST",
        )
        try:
            with self.http.open(request, timeout=30) as response:
                self.assertEqual(response.status, 200)
                return response.headers.get("Content-Type", ""), response.read().decode("utf-8", errors="replace")
        except HTTPError as error:
            body = error.read().decode("utf-8", errors="replace")
            self.fail(f"Gateway returned HTTP {error.code} for streaming {path}: {body[:2000]}")
        except (OSError, URLError) as error:
            self.fail(f"Gateway streaming request failed for {path}: {error}")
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

    def test_request_boundary_rejects_multipart_and_oversized_json_before_litellm(self) -> None:
        multipart = Request(
            self.gateway_base + "/v1/files",
            data=b"",
            headers={
                "Content-Type": "multipart/form-data; boundary=shadow-test",
                "Authorization": f"Bearer {GATEWAY_MASTER_KEY}",
            },
            method="POST",
        )
        try:
            with self.http.open(multipart, timeout=10) as response:
                status = response.status
                body = response.read().decode("utf-8", errors="replace")
        except HTTPError as error:
            status = error.code
            body = error.read().decode("utf-8", errors="replace")
        self.assertEqual(status, 415, body)
        self.assertIn("multipart_not_supported", body)

        # File/batch/skill resource APIs are outside the supported inference
        # contract. Reject every operation before LiteLLM auth, storage or provider routing.
        unsupported_resources = (
            ("/v1/files", "GET"),
            ("/openai/v1/files", "GET"),
            ("/anthropic/v1/files/file-123/content", "GET"),
            ("/v1/files/file-123", "DELETE"),
            ("/v1/files/file-123/content", "GET"),
            ("/v1/batches", "POST"),
            ("/openai/v1/batches", "POST"),
            ("/anthropic/v1/batches/batch-123/cancel", "POST"),
            ("/v1/skills", "GET"),
            ("/anthropic/v1/skills", "GET"),
            ("/v1/skills/skill-123/archive", "GET"),
            ("/skill-hub/skills", "GET"),
            ("/guardrails/test_custom_code", "POST"),
            ("/v2/guardrails/list", "GET"),
            ("/apply_guardrail", "POST"),
            ("/v1/mcp/server", "GET"),
            ("/mcp", "POST"),
            ("/mcp-rest/tools/call", "POST"),
            ("/authorize", "GET"),
            ("/token", "POST"),
            ("/.well-known/oauth-authorization-server", "GET"),
            ("/some-server/register", "POST"),
            ("/v1/agents", "GET"),
            ("/v1/a2a/discover", "GET"),
            ("/v1/vector_stores", "GET"),
            ("/v1/indexes", "POST"),
            ("/v1/tool", "POST"),
            ("/policies/resolve", "POST"),
            ("/v1/realtime", "GET"),
            ("/.well-known/agent-skills/index.json", "GET"),
        )
        for path, method in unsupported_resources:
            request = Request(
                self.gateway_base + path,
                data=b"{}" if method == "POST" else None,
                headers={"Content-Type": "application/json", "Authorization": f"Bearer {GATEWAY_MASTER_KEY}"},
                method=method,
            )
            try:
                with self.http.open(request, timeout=10) as response:
                    resource_status = response.status
                    resource_body = response.read().decode("utf-8", errors="replace")
            except HTTPError as error:
                resource_status = error.code
                resource_body = error.read().decode("utf-8", errors="replace")
            self.assertEqual(resource_status, 404, f"{method} {path}: {resource_body}")
            self.assertIn("unsupported_endpoint", resource_body)

        connection = http.client.HTTPConnection("127.0.0.1", self.gateway_port, timeout=10)
        try:
            connection.putrequest("POST", "/v1/chat/completions")
            connection.putheader("Content-Type", "application/json")
            connection.putheader("Authorization", f"Bearer {GATEWAY_MASTER_KEY}")
            connection.putheader("Content-Length", str(32 * 1024 * 1024 + 1))
            connection.endheaders()
            response = connection.getresponse()
            body = response.read().decode("utf-8", errors="replace")
            self.assertEqual(response.status, 413, body)
            self.assertIn("32 MiB", body)
        finally:
            connection.close()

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

    def test_openai_and_anthropic_streaming_tool_calls_round_trip(self) -> None:
        tool = {
            "type": "function",
            "function": {
                "name": "get_weather",
                "description": "Get weather for a city",
                "parameters": {"type": "object", "properties": {"city": {"type": "string"}}, "required": ["city"]},
            },
        }
        openai_type, openai_body = self._post_stream(
            "/v1/chat/completions",
            {"model": "router-openai-mock", "messages": [{"role": "user", "content": "Use get_weather for Lisbon."}], "tools": [tool], "tool_choice": "auto", "stream": True},
            {"Authorization": f"Bearer {GATEWAY_MASTER_KEY}"},
        )
        self.assertIn("text/event-stream", openai_type)
        openai_events = [
            json.loads(line[6:])
            for line in openai_body.splitlines()
            if line.startswith("data: ") and line[6:].strip() != "[DONE]"
        ]
        self.assertTrue(openai_body.rstrip().endswith("data: [DONE]"))
        openai_fragments = []
        openai_tool_name = None
        for event in openai_events:
            for call in event.get("choices", [{}])[0].get("delta", {}).get("tool_calls", []):
                function = call.get("function", {})
                openai_tool_name = function.get("name") or openai_tool_name
                openai_fragments.append(function.get("arguments", ""))
        self.assertEqual(openai_tool_name, "get_weather")
        self.assertEqual(json.loads("".join(openai_fragments)), {"city": "Lisbon"})

        anthropic_type, anthropic_body = self._post_stream(
            "/v1/messages",
            {"model": "router-anthropic-mock", "messages": [{"role": "user", "content": "Use get_weather for Lisbon."}], "tools": [{"name": "get_weather", "description": tool["function"]["description"], "input_schema": tool["function"]["parameters"]}], "stream": True, "max_tokens": 64},
            {"x-api-key": GATEWAY_MASTER_KEY, "anthropic-version": "2023-06-01"},
        )
        self.assertIn("text/event-stream", anthropic_type)
        anthropic_events: list[tuple[str | None, dict]] = []
        current_event: str | None = None
        for line in anthropic_body.splitlines():
            if line.startswith("event: "):
                current_event = line[7:]
            elif line.startswith("data: "):
                anthropic_events.append((current_event, json.loads(line[6:])))
                current_event = None
        self.assertTrue(any(name == "message_start" for name, _ in anthropic_events))
        self.assertTrue(any(name == "message_stop" for name, _ in anthropic_events))
        tool_start = next(payload for name, payload in anthropic_events if name == "content_block_start")
        self.assertEqual(tool_start["content_block"]["type"], "tool_use")
        self.assertEqual(tool_start["content_block"]["name"], "get_weather")
        partial_json = "".join(
            payload["delta"].get("partial_json", "")
            for name, payload in anthropic_events
            if name == "content_block_delta"
        )
        self.assertEqual(json.loads(partial_json), {"city": "Lisbon"})

        records = self.mock_server.records  # type: ignore[attr-defined]
        self.assertEqual(len(records), 2, f"Unexpected streaming upstream request count: {records!r}")
        self.assertEqual([record["path"] for record in records], ["/v1/chat/completions", "/v1/messages"])
        self.assertEqual([record["model"] for record in records], ["mock-openai", "mock-anthropic"])
        self.assertTrue(all(record["stream"] and record["has_tools"] for record in records))
        self.assertTrue(records[0]["has_bearer"] and not records[0]["has_x_api_key"])
        self.assertTrue(records[1]["has_x_api_key"] and records[1]["has_anthropic_version"])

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
