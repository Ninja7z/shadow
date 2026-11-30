"""Offline text-completion matrix for every public provider catalog adapter.

All upstream API bases are replaced with a loopback HTTP mock. Socket connections
outside loopback are blocked for the duration of the test, so no provider API,
credential, quota, or external network is used.
"""
from __future__ import annotations

import json
import os
import socket
import threading
import unittest
os.environ.update({"NO_PROXY": "*", "no_proxy": "*", "HTTP_PROXY": "", "HTTPS_PROXY": "", "ALL_PROXY": "", "http_proxy": "", "https_proxy": "", "all_proxy": ""})
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlsplit

import litellm
import yaml
from litellm import completion

ROOT = Path(__file__).resolve().parents[1]
CATALOG = ROOT / "config" / "providers.catalog.yaml"
MARKER = "SHADOW_PROVIDER_MATRIX_OK"
TOOL_NAME = "get_weather"
TOOL_ARGUMENTS = {"city": "Lisbon"}
BASE_PATHS = {
    "openai": "/v1",
    "anthropic": "",
    "inflection-pi": "/v1",
    "inflection-pi-preview": "/v1",
    "gemini": "/v1beta",
    "groq": "/openai/v1",
    "openrouter": "/api/v1",
    "huggingface": "/v1",
    "requesty": "/v1",
    "gonka": "/v1",
    "bazaarlink": "/v1",
    "cloudflare": "/client/v4/accounts/test/ai/v1",
    "deepseek": "/beta",
    "mistral": "/v1",
}
EXPECTED_PATHS = {
    "openai": "/v1/chat/completions",
    "anthropic": "/v1/messages",
    "inflection-pi": "/v1/chat/completions",
    "inflection-pi-preview": "/v1/chat/completions",
    "gemini": "/v1beta/models/",
    "groq": "/openai/v1/chat/completions",
    "openrouter": "/api/v1/chat/completions",
    "huggingface": "/v1/chat/completions",
    "requesty": "/v1/chat/completions",
    "gonka": "/v1/chat/completions",
    "bazaarlink": "/v1/chat/completions",
    "cloudflare": "/client/v4/accounts/test/ai/v1/chat/completions",
    "deepseek": "/beta/chat/completions",
    "mistral": "/v1/chat/completions",
}


class MockProviderHandler(BaseHTTPRequestHandler):
    requests: list[dict[str, object]] = []

    def log_message(self, *_args: object) -> None:
        return

    def do_POST(self) -> None:
        length = int(self.headers.get("content-length", "0"))
        raw_body = self.rfile.read(length)
        try:
            body = json.loads(raw_body)
        except (json.JSONDecodeError, UnicodeDecodeError):
            body = {}
        self.requests.append(
            {
                "path": self.path,
                "host": self.headers.get("host", ""),
                "header_names": {name.lower() for name in self.headers.keys()},
                "auth_matches_test_key": any(
                    value in {"sk-shadow-test-only", "Bearer sk-shadow-test-only"}
                    for value in (self.headers.get("authorization"), self.headers.get("x-api-key"), self.headers.get("x-goog-api-key"))
                ),
                "body": body,
            }
        )

        is_tool_request = bool(body.get("tools"))
        if ":generateContent" in self.path:
            part = {"functionCall": {"name": TOOL_NAME, "args": TOOL_ARGUMENTS}} if is_tool_request else {"text": MARKER}
            response = {
                "candidates": [
                    {"content": {"role": "model", "parts": [part]}, "finishReason": "STOP"}
                ],
                "usageMetadata": {"promptTokenCount": 1, "candidatesTokenCount": 1, "totalTokenCount": 2},
            }
        elif self.path.endswith("/messages"):
            content = [{"type": "tool_use", "id": "toolu_shadow_mock", "name": TOOL_NAME, "input": TOOL_ARGUMENTS}] if is_tool_request else [{"type": "text", "text": MARKER}]
            response = {
                "id": "msg_shadow_mock",
                "type": "message",
                "role": "assistant",
                "model": "mock",
                "content": content,
                "stop_reason": "tool_use" if is_tool_request else "end_turn",
                "stop_sequence": None,
                "usage": {"input_tokens": 1, "output_tokens": 1},
            }
        else:
            message = {"role": "assistant", "content": None, "tool_calls": [{"id": "call_shadow_mock", "type": "function", "function": {"name": TOOL_NAME, "arguments": json.dumps(TOOL_ARGUMENTS)}}]} if is_tool_request else {"role": "assistant", "content": MARKER}
            response = {
                "id": "chatcmpl_shadow_mock",
                "object": "chat.completion",
                "created": 1,
                "model": "mock",
                "service_tier": "default",
                "choices": [
                    {"index": 0, "message": message, "finish_reason": "tool_calls" if is_tool_request else "stop"}
                ],
                "usage": {"prompt_tokens": 1, "completion_tokens": 1, "total_tokens": 2},
            }

        payload = json.dumps(response).encode("utf-8")
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(payload)))
        self.end_headers()
        self.wfile.write(payload)


class ProviderAdapterMockMatrixTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        litellm.telemetry = False
        litellm.set_verbose = False
        cls.server = ThreadingHTTPServer(("127.0.0.1", 0), MockProviderHandler)
        cls.thread = threading.Thread(target=cls.server.serve_forever, daemon=True)
        cls.thread.start()
        cls.origin = f"http://127.0.0.1:{cls.server.server_port}"

    @classmethod
    def tearDownClass(cls) -> None:
        cls.server.shutdown()
        cls.server.server_close()
        cls.thread.join(timeout=2)

    def test_all_provider_adapters_complete_against_loopback_only(self) -> None:
        catalog = yaml.safe_load(CATALOG.read_text(encoding="utf-8"))["providers"]
        self.assertEqual(len(catalog), 14)
        MockProviderHandler.requests.clear()
        failures: list[str] = []

        original_connect = socket.socket.connect
        original_connect_ex = socket.socket.connect_ex

        def loopback_only_connect(sock: socket.socket, address: object) -> object:
            host = address[0] if isinstance(address, tuple) and address else None
            if host not in {"127.0.0.1", "::1"}:
                raise AssertionError(f"blocked non-loopback connection: {host!r}")
            return original_connect(sock, address)  # type: ignore[arg-type]

        def loopback_only_connect_ex(sock: socket.socket, address: object) -> int:
            host = address[0] if isinstance(address, tuple) and address else None
            if host not in {"127.0.0.1", "::1"}:
                raise AssertionError(f"blocked non-loopback connection: {host!r}")
            return original_connect_ex(sock, address)  # type: ignore[arg-type]

        try:
            socket.socket.connect = loopback_only_connect  # type: ignore[method-assign]
            socket.socket.connect_ex = loopback_only_connect_ex  # type: ignore[method-assign]
            for provider in catalog:
                provider_id = provider["id"]
                api_base = self.origin + BASE_PATHS[provider_id]
                before = len(MockProviderHandler.requests)
                try:
                    result = completion(
                        model=provider["model"],
                        messages=[{"role": "user", "content": "Reply with the exact marker."}],
                        api_key="sk-shadow-test-only",
                        api_base=api_base,
                        temperature=0,
                        max_tokens=16,
                        timeout=8,
                    )
                    content = result.choices[0].message.content
                    self.assertIn(MARKER, str(content), provider_id)
                    self.assertEqual(len(MockProviderHandler.requests), before + 1, provider_id)
                    request = MockProviderHandler.requests[-1]
                    parsed_base = urlsplit(api_base)
                    self.assertEqual(request["host"], parsed_base.netloc, provider_id)
                    self.assertTrue(str(request["path"]).startswith(EXPECTED_PATHS[provider_id]), provider_id)
                    self.assertTrue(request["auth_matches_test_key"], f"{provider_id} did not forward the dummy test key")
                    if provider_id == "inflection-pi":
                        self.assertEqual(request["body"].get("model"), "inflection_3_pi")
                    elif provider_id == "inflection-pi-preview":
                        self.assertEqual(request["body"].get("model"), "Pi-3.1")
                    print(f"PASS {provider_id}: {request['path']}")
                except Exception as exc:  # continue through the matrix to report every adapter failure
                    failures.append(f"{provider_id}: {type(exc).__name__}: {exc}")
        finally:
            socket.socket.connect = original_connect  # type: ignore[method-assign]
            socket.socket.connect_ex = original_connect_ex  # type: ignore[method-assign]

        self.assertEqual(len(MockProviderHandler.requests), len(catalog), "every provider must hit only the loopback mock")
        self.assertEqual(failures, [], "provider adapter failures:\n" + "\n".join(failures))

    def test_all_provider_adapters_normalize_function_tool_calls(self) -> None:
        catalog = yaml.safe_load(CATALOG.read_text(encoding="utf-8"))["providers"]
        MockProviderHandler.requests.clear()
        tool = {
            "type": "function",
            "function": {
                "name": TOOL_NAME,
                "description": "Get weather for a city",
                "parameters": {
                    "type": "object",
                    "properties": {"city": {"type": "string"}},
                    "required": ["city"],
                },
            },
        }
        failures: list[str] = []

        original_connect = socket.socket.connect
        original_connect_ex = socket.socket.connect_ex

        def loopback_only_connect(sock: socket.socket, address: object) -> object:
            host = address[0] if isinstance(address, tuple) and address else None
            if host not in {"127.0.0.1", "::1"}:
                raise AssertionError(f"blocked non-loopback connection: {host!r}")
            return original_connect(sock, address)  # type: ignore[arg-type]

        def loopback_only_connect_ex(sock: socket.socket, address: object) -> int:
            host = address[0] if isinstance(address, tuple) and address else None
            if host not in {"127.0.0.1", "::1"}:
                raise AssertionError(f"blocked non-loopback connection: {host!r}")
            return original_connect_ex(sock, address)  # type: ignore[arg-type]

        try:
            socket.socket.connect = loopback_only_connect  # type: ignore[method-assign]
            socket.socket.connect_ex = loopback_only_connect_ex  # type: ignore[method-assign]
            for provider in catalog:
                provider_id = provider["id"]
                api_base = self.origin + BASE_PATHS[provider_id]
                before = len(MockProviderHandler.requests)
                try:
                    result = completion(
                        model=provider["model"],
                        messages=[{"role": "user", "content": "Use get_weather for Lisbon."}],
                        tools=[tool],
                        tool_choice="auto",
                        api_key="sk-shadow-test-only",
                        api_base=api_base,
                        temperature=0,
                        max_tokens=32,
                        timeout=8,
                    )
                    tool_calls = result.choices[0].message.tool_calls or []
                    self.assertTrue(tool_calls, f"{provider_id} returned no normalized tool calls")
                    self.assertEqual(tool_calls[0].function.name, TOOL_NAME, provider_id)
                    self.assertEqual(json.loads(tool_calls[0].function.arguments), TOOL_ARGUMENTS, provider_id)
                    self.assertEqual(len(MockProviderHandler.requests), before + 1, provider_id)
                    request = MockProviderHandler.requests[-1]
                    parsed_base = urlsplit(api_base)
                    self.assertEqual(request["host"], parsed_base.netloc, provider_id)
                    self.assertTrue(str(request["path"]).startswith(EXPECTED_PATHS[provider_id]), provider_id)
                    self.assertTrue(request["auth_matches_test_key"], f"{provider_id} did not forward the dummy test key")
                    if provider_id == "inflection-pi":
                        self.assertEqual(request["body"].get("model"), "inflection_3_pi")
                    elif provider_id == "inflection-pi-preview":
                        self.assertEqual(request["body"].get("model"), "Pi-3.1")
                    self.assertTrue(request["body"].get("tools"), f"{provider_id} did not serialize the tool definition")
                    serialized_tool = request["body"]["tools"][0]
                    if provider_id == "anthropic":
                        self.assertIn("input_schema", serialized_tool, provider_id)
                    elif provider_id == "gemini":
                        self.assertIn("function_declarations", serialized_tool, provider_id)
                    else:
                        self.assertIn("function", serialized_tool, provider_id)
                        self.assertIn("parameters", serialized_tool["function"], provider_id)
                    print(f"PASS tool-call {provider_id}: {request['path']}")
                except Exception as exc:
                    failures.append(f"{provider_id}: {type(exc).__name__}: {exc}")
        finally:
            socket.socket.connect = original_connect  # type: ignore[method-assign]
            socket.socket.connect_ex = original_connect_ex  # type: ignore[method-assign]

        self.assertEqual(len(MockProviderHandler.requests), len(catalog), "every provider must hit only the loopback mock")
        self.assertEqual(failures, [], "provider tool-call failures:\n" + "\n".join(failures))


if __name__ == "__main__":
    unittest.main(verbosity=2)
