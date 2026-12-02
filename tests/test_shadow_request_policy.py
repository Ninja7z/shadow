"""Security and stability tests for Shadow's ASGI request boundary."""
import asyncio
import unittest

from scripts.shadow_request_policy import ShadowRequestPolicy


class ShadowRequestPolicyTests(unittest.TestCase):
    def scope(self, *, scope_type="http", headers=(), http_version="1.1", path="/v1/chat/completions", method="POST"):
        return {
            "type": scope_type,
            "asgi": {"version": "3.0"},
            "http_version": http_version,
            "method": method,
            "scheme": "http",
            "path": path,
            "raw_path": path.encode("utf-8"),
            "query_string": b"",
            "headers": list(headers),
            "client": ("127.0.0.1", 40000),
            "server": ("127.0.0.1", 4000),
        }

    def run_policy(self, messages, *, headers=(), scope=None, app=None, **options):
        pending = list(messages)
        received = []
        sent = []
        reads = 0
        app_calls = 0

        async def receive():
            nonlocal reads
            reads += 1
            if pending:
                return pending.pop(0)
            return {"type": "http.disconnect"}

        async def send(message):
            sent.append(message)

        async def default_app(app_scope, app_receive, app_send):
            while True:
                message = await app_receive()
                received.append(message)
                if message["type"] == "http.disconnect":
                    break
                if message["type"] == "http.request" and not message.get("more_body", False):
                    if not message.get("more_trailers", False):
                        break
                if message["type"] == "http.request.trailers" and not message.get("more_trailers", False):
                    break
            await app_send({"type": "http.response.start", "status": 200, "headers": []})
            await app_send({"type": "http.response.body", "body": b"ok", "more_body": False})

        downstream = app or default_app

        async def wrapped(app_scope, app_receive, app_send):
            nonlocal app_calls
            app_calls += 1
            await downstream(app_scope, app_receive, app_send)

        policy = ShadowRequestPolicy(wrapped, **options)
        asyncio.run(policy(scope or self.scope(headers=headers), receive, send))
        return app_calls, reads, received, sent

    @staticmethod
    def status(sent):
        starts = [message for message in sent if message["type"] == "http.response.start"]
        return starts[0]["status"] if starts else None

    def test_json_body_chunks_are_coalesced_and_response_sse_chunks_are_preserved(self):
        messages = [
            {"type": "http.request", "body": b'{"model":', "more_body": True},
            {"type": "http.request", "body": b'"local"}', "more_body": False},
        ]
        downstream_messages = []

        async def app(scope, receive, send):
            downstream_messages.append(await receive())
            await send({"type": "http.response.start", "status": 200, "headers": []})
            await send({"type": "http.response.body", "body": b"data: one\n\n", "more_body": True})
            await send({"type": "http.response.body", "body": b"data: two\n\n", "more_body": False})

        app_calls, reads, _, sent = self.run_policy(messages, app=app)
        self.assertEqual(app_calls, 1)
        self.assertEqual(reads, 2)
        self.assertEqual(len(downstream_messages), 1)
        self.assertEqual(downstream_messages[0]["body"], b'{"model":"local"}')
        self.assertFalse(downstream_messages[0]["more_body"])
        bodies = [message["body"] for message in sent if message["type"] == "http.response.body"]
        self.assertEqual(bodies, [b"data: one\n\n", b"data: two\n\n"])

    def test_request_trailers_are_replayed_after_the_coalesced_body(self):
        messages = [
            {"type": "http.request", "body": b'{"x":1}', "more_body": False, "more_trailers": True},
            {"type": "http.request.trailers", "headers": [(b"x-checksum", b"ok")], "more_trailers": False},
        ]
        seen = []

        async def app(scope, receive, send):
            seen.append(await receive())
            seen.append(await receive())
            await send({"type": "http.response.start", "status": 200, "headers": []})
            await send({"type": "http.response.body", "body": b"ok", "more_body": False})

        _, _, _, sent = self.run_policy(messages, app=app)
        self.assertEqual(seen[0]["body"], b'{"x":1}')
        self.assertTrue(seen[0]["more_trailers"])
        self.assertEqual(seen[1]["type"], "http.request.trailers")
        self.assertEqual(self.status(sent), 200)

    def test_non_bytes_request_body_chunk_is_rejected(self):
        calls, reads, _, sent = self.run_policy(
            [{"type": "http.request", "body": "not-bytes", "more_body": False}]
        )
        self.assertEqual(calls, 0)
        self.assertEqual(reads, 1)
        self.assertEqual(self.status(sent), 400)

    def test_non_iterable_request_trailer_headers_are_rejected(self):
        messages = [
            {"type": "http.request", "body": b"{}", "more_body": False, "more_trailers": True},
            {"type": "http.request.trailers", "headers": None, "more_trailers": False},
        ]
        calls, reads, _, sent = self.run_policy(messages)
        self.assertEqual(calls, 0)
        self.assertEqual(reads, 2)
        self.assertEqual(self.status(sent), 400)

    def test_request_trailers_must_follow_a_complete_body_that_declared_them(self):
        cases = (
            [
                {"type": "http.request", "body": b"partial", "more_body": True},
                {"type": "http.request.trailers", "headers": [], "more_trailers": False},
            ],
            [
                {"type": "http.request", "body": b"{}", "more_body": False, "more_trailers": True},
                {"type": "http.request", "body": b"extra", "more_body": False},
            ],
        )
        for messages in cases:
            with self.subTest(messages=messages):
                calls, reads, _, sent = self.run_policy(messages)
                self.assertEqual(calls, 0)
                self.assertEqual(self.status(sent), 400)

    def test_malformed_asgi_message_and_non_boolean_completion_flags_are_rejected(self):
        cases = (
            [None],
            [{"type": 123}],
            [{"type": "http.request", "body": b"{}", "more_body": "false"}],
            [{"type": "http.request", "body": b"{}", "more_body": False, "more_trailers": "false"}],
        )
        for messages in cases:
            with self.subTest(messages=messages):
                calls, reads, _, sent = self.run_policy(messages)
                self.assertEqual(calls, 0)
                self.assertEqual(self.status(sent), 400)

    def test_request_trailer_message_count_is_bounded(self):
        messages = [
            {"type": "http.request", "body": b"{}", "more_body": False, "more_trailers": True}
        ]
        messages.extend(
            {
                "type": "http.request.trailers",
                "headers": [],
                "more_trailers": index < 16,
            }
            for index in range(17)
        )
        calls, reads, _, sent = self.run_policy(messages)
        self.assertEqual(calls, 0)
        self.assertEqual(reads, 18)
        self.assertEqual(self.status(sent), 431)

    def test_request_trailer_field_count_is_bounded_incrementally(self):
        messages = [
            {"type": "http.request", "body": b"{}", "more_body": False, "more_trailers": True},
            {
                "type": "http.request.trailers",
                "headers": [(b"x", b"")] * 129,
                "more_trailers": False,
            },
        ]
        calls, reads, _, sent = self.run_policy(messages)
        self.assertEqual(calls, 0)
        self.assertEqual(reads, 2)
        self.assertEqual(self.status(sent), 431)

    def test_malformed_request_trailer_header_is_rejected(self):
        messages = [
            {"type": "http.request", "body": b"{}", "more_body": False, "more_trailers": True},
            {
                "type": "http.request.trailers",
                "headers": [("x-invalid", b"value")],
                "more_trailers": False,
            },
        ]
        calls, reads, _, sent = self.run_policy(messages)
        self.assertEqual(calls, 0)
        self.assertEqual(reads, 2)
        self.assertEqual(self.status(sent), 400)

    def test_malformed_request_trailer_pair_is_rejected(self):
        messages = [
            {"type": "http.request", "body": b"{}", "more_body": False, "more_trailers": True},
            {"type": "http.request.trailers", "headers": [(b"x-incomplete",)], "more_trailers": False},
        ]
        calls, reads, _, sent = self.run_policy(messages)
        self.assertEqual(calls, 0)
        self.assertEqual(reads, 2)
        self.assertEqual(self.status(sent), 400)

    def test_request_trailer_bytes_are_bounded(self):
        messages = [
            {"type": "http.request", "body": b"{}", "more_body": False, "more_trailers": True},
            {
                "type": "http.request.trailers",
                "headers": [(b"x-large", b"x" * (64 * 1024))],
                "more_trailers": False,
            },
        ]
        calls, reads, _, sent = self.run_policy(messages)
        self.assertEqual(calls, 0)
        self.assertEqual(reads, 2)
        self.assertEqual(self.status(sent), 431)

    def test_unknown_asgi_request_message_is_rejected_without_buffering(self):
        calls, reads, _, sent = self.run_policy(
            [{"type": "http.request.debug", "payload": b"x" * 1024}]
        )
        self.assertEqual(calls, 0)
        self.assertEqual(reads, 1)
        self.assertEqual(self.status(sent), 400)

    def test_file_batch_and_skill_resource_routes_are_rejected_before_litellm(self):
        cases = (
            ("/v1/files", "GET"),
            ("/v1/files/file-123", "GET"),
            ("/v1/files/file-123/content", "GET"),
            ("/v1/files/file-123", "DELETE"),
            ("/files", "GET"),
            ("/openai/v1/files", "GET"),
            ("/anthropic/v1/files/file-123/content", "GET"),
            ("/azure/openai/files", "DELETE"),
            ("/v1/batches", "POST"),
            ("/openai/v1/batches/batch-123", "GET"),
            ("/anthropic/v1/batches/batch-123/cancel", "POST"),
            ("/v1/skills", "GET"),
            ("/v1/skills/skill-123/archive", "GET"),
            ("/anthropic/v1/skills", "GET"),
            ("/guardrails", "POST"),
            ("/guardrails/test_custom_code", "POST"),
            ("/v2/guardrails/list", "GET"),
            ("/guardrails/register", "POST"),
            ("/guardrails/apply_guardrail", "POST"),
            ("/apply_guardrail", "POST"),
            ("/v1/mcp/server", "GET"),
            ("/v1/mcp/server/register", "POST"),
            ("/mcp", "POST"),
            ("/mcp/sse", "GET"),
            ("/mcp-rest/tools/list", "GET"),
            ("/mcp-rest/tools/call", "POST"),
            ("/authorize", "GET"),
            ("/token", "POST"),
            ("/some-server/authorize", "GET"),
            ("/.well-known/oauth-authorization-server", "GET"),
            ("/.well-known/openid-configuration", "GET"),
            ("/oauth/client-metadata.json", "GET"),
            ("/v1/agents", "GET"),
            ("/v1beta/agents", "POST"),
            ("/v1/a2a/discover", "GET"),
            ("/a2a/agent-123/message/stream", "POST"),
            ("/v1/vector_stores", "GET"),
            ("/vector_store/list", "GET"),
            ("/v1/indexes", "POST"),
            ("/v1/tool", "POST"),
            ("/search_tools", "GET"),
            ("/policies/resolve", "POST"),
            ("/policy/validate", "POST"),
            ("/utils/test_policies_and_guardrails", "POST"),
            ("/v1/realtime", "GET"),
            ("/.well-known/agent-skills/index.json", "GET"),
            ("/.well-known/skills/index.json", "GET"),
            ("/skill-hub/skills", "GET"),
        )
        for path, method in cases:
            with self.subTest(path=path, method=method):
                calls, reads, _, sent = self.run_policy(
                    [], scope=self.scope(path=path, method=method)
                )
                self.assertEqual(calls, 0)
                self.assertEqual(reads, 0)
                self.assertEqual(self.status(sent), 404)

    def test_supported_inference_routes_are_not_blocked_by_resource_guard(self):
        for path in ("/v1/chat/completions", "/v1/responses", "/v1/messages", "/v1/images/generations"):
            with self.subTest(path=path):
                calls, reads, _, sent = self.run_policy(
                    [{"type": "http.request", "body": b"{}", "more_body": False}],
                    scope=self.scope(path=path),
                )
                self.assertEqual(calls, 1)
                self.assertEqual(reads, 1)
                self.assertEqual(self.status(sent), 200)

    def test_chat_completions_tool_payload_remains_supported(self):
        body = (
            b'{"model":"shadow-auto","messages":[{"role":"user","content":"find this"}],'
            b'"tools":[{"type":"function","function":{"name":"lookup","parameters":{"type":"object"}}}]}'
        )
        calls, reads, received, sent = self.run_policy(
            [{"type": "http.request", "body": body, "more_body": False}],
            scope=self.scope(path="/v1/chat/completions"),
        )
        self.assertEqual(calls, 1)
        self.assertEqual(reads, 1)
        self.assertEqual(received[0]["body"], body)
        self.assertEqual(self.status(sent), 200)

    def test_multipart_upload_is_rejected_before_body_read_or_parser(self):
        app_called = []
        async def app(scope, receive, send):
            app_called.append(True)
        messages = [{"type": "http.request", "body": b"upload", "more_body": False}]
        calls, reads, _, sent = self.run_policy(
            messages,
            headers=((b"content-type", b"multipart/form-data; boundary=shadow"),),
            app=app,
        )
        self.assertEqual(calls, 0)
        self.assertEqual(reads, 0)
        self.assertFalse(app_called)
        self.assertEqual(self.status(sent), 415)

    def test_compressed_request_body_is_rejected_before_body_read(self):
        calls, reads, _, sent = self.run_policy(
            [{"type": "http.request", "body": b"compressed", "more_body": False}],
            headers=((b"content-encoding", b"gzip"),),
        )
        self.assertEqual(calls, 0)
        self.assertEqual(reads, 0)
        self.assertEqual(self.status(sent), 415)

    def test_conflicting_content_length_is_rejected(self):
        calls, reads, _, sent = self.run_policy(
            [],
            headers=((b"content-length", b"5"), (b"content-length", b"9")),
        )
        self.assertEqual(calls, 0)
        self.assertEqual(reads, 0)
        self.assertEqual(self.status(sent), 400)

    def test_content_length_accepts_only_decimal_digits_with_outer_http_whitespace(self):
        for invalid in (b"+10", b"-1", b"1_0", b"1 0", b"", b"10x"):
            with self.subTest(content_length=invalid):
                calls, reads, _, sent = self.run_policy(
                    [], headers=((b"content-length", invalid),)
                )
                self.assertEqual(calls, 0)
                self.assertEqual(reads, 0)
                self.assertEqual(self.status(sent), 400)

        calls, reads, received, sent = self.run_policy(
            [{"type": "http.request", "body": b"{}", "more_body": False}],
            headers=((b"content-length", b" \t2\t "),),
        )
        self.assertEqual(calls, 1)
        self.assertEqual(reads, 1)
        self.assertEqual(received[0]["body"], b"{}")
        self.assertEqual(self.status(sent), 200)

    def test_very_long_content_length_is_rejected_without_integer_conversion(self):
        calls, reads, _, sent = self.run_policy(
            [], headers=((b"content-length", b"9" * 10000),)
        )
        self.assertEqual(calls, 0)
        self.assertEqual(reads, 0)
        self.assertEqual(self.status(sent), 413)

    def test_duplicate_identical_content_length_is_rejected(self):
        calls, reads, _, sent = self.run_policy(
            [],
            headers=((b"content-length", b"2"), (b"content-length", b"2")),
        )
        self.assertEqual(calls, 0)
        self.assertEqual(reads, 0)
        self.assertEqual(self.status(sent), 400)

    def test_body_slot_is_released_when_downstream_app_raises(self):
        async def run():
            async def receive():
                return {"type": "http.request", "body": b"{}", "more_body": False}

            async def send(_message):
                return None

            async def failing_app(scope, receive, send):
                raise RuntimeError("downstream failed")

            async def successful_app(scope, receive, send):
                await send({"type": "http.response.start", "status": 200, "headers": []})
                await send({"type": "http.response.body", "body": b"ok", "more_body": False})

            policy = ShadowRequestPolicy(failing_app, max_concurrent_requests=1)
            try:
                await policy(self.scope(), receive, send)
            except RuntimeError:
                pass
            else:
                self.fail("downstream exception should propagate")

            policy.app = successful_app
            next_sent = []
            async def next_send(message):
                next_sent.append(message)
            await policy(self.scope(), receive, next_send)
            return next_sent

        sent = asyncio.run(run())
        self.assertEqual(self.status(sent), 200)

    def test_body_slot_is_released_when_body_read_is_cancelled(self):
        async def run():
            waiting = asyncio.Event()
            never = asyncio.Event()
            async def blocked_receive():
                waiting.set()
                await never.wait()

            async def send(_message):
                return None

            async def successful_app(scope, receive, send):
                await receive()
                await send({"type": "http.response.start", "status": 200, "headers": []})
                await send({"type": "http.response.body", "body": b"ok", "more_body": False})

            policy = ShadowRequestPolicy(successful_app, max_concurrent_requests=1)

            first = asyncio.create_task(policy(self.scope(), blocked_receive, send))
            await waiting.wait()
            first.cancel()
            with self.assertRaises(asyncio.CancelledError):
                await first

            second_sent = []

            async def second_receive():
                return {"type": "http.request", "body": b"{}", "more_body": False}

            async def second_send(message):
                second_sent.append(message)
            await policy(self.scope(), second_receive, second_send)
            return second_sent

        sent = asyncio.run(run())
        self.assertEqual(self.status(sent), 200)

    def test_declared_oversized_body_is_rejected_without_reading(self):
        calls, reads, _, sent = self.run_policy(
            [],
            headers=((b"content-length", str(32 * 1024 * 1024 + 1).encode("ascii")),),
        )
        self.assertEqual(calls, 0)
        self.assertEqual(reads, 0)
        self.assertEqual(self.status(sent), 413)

    def test_chunked_oversized_body_is_rejected_before_downstream(self):
        messages = [
            {"type": "http.request", "body": b"x" * 8, "more_body": True},
            {"type": "http.request", "body": b"y" * 9, "more_body": False},
        ]
        calls, reads, _, sent = self.run_policy(messages, max_request_body_bytes=16)
        self.assertEqual(calls, 0)
        self.assertEqual(reads, 2)
        self.assertEqual(self.status(sent), 413)

    def test_excessive_tiny_chunks_are_rejected_to_bound_fragmentation_cpu(self):
        messages = [
            {"type": "http.request", "body": b"x", "more_body": i < 4}
            for i in range(5)
        ]
        calls, reads, _, sent = self.run_policy(messages, max_request_body_chunks=4)
        self.assertEqual(calls, 0)
        self.assertEqual(reads, 5)
        self.assertEqual(self.status(sent), 400)

    def test_idle_body_timeout_returns_408(self):
        async def run():
            never = asyncio.Event()
            sent = []
            app_called = False

            async def receive():
                await never.wait()

            async def send(message):
                sent.append(message)

            async def app(scope, receive, send):
                nonlocal app_called
                app_called = True

            policy = ShadowRequestPolicy(app, read_idle_timeout_seconds=0.01, read_total_timeout_seconds=1)
            await policy(self.scope(), receive, send)
            return app_called, sent

        app_called, sent = asyncio.run(run())
        self.assertFalse(app_called)
        self.assertEqual(self.status(sent), 408)

    def test_capacity_returns_503_without_forwarding_when_all_slots_are_busy(self):
        async def run():
            started = asyncio.Event()
            release = asyncio.Event()
            app_calls = 0
            first_sent = []
            second_sent = []

            async def app(scope, receive, send):
                nonlocal app_calls
                app_calls += 1
                started.set()
                await release.wait()
                await send({"type": "http.response.start", "status": 200, "headers": []})
                await send({"type": "http.response.body", "body": b"ok", "more_body": False})

            policy = ShadowRequestPolicy(
                app,
                max_request_body_bytes=16,
                max_concurrent_requests=1,
                queue_timeout_seconds=0.01,
            )

            async def first_receive():
                return {"type": "http.request", "body": b"{}", "more_body": False}

            async def first_send(message):
                first_sent.append(message)

            async def second_receive():
                return {"type": "http.request", "body": b"{}", "more_body": False}

            async def second_send(message):
                second_sent.append(message)

            first_task = asyncio.create_task(policy(self.scope(), first_receive, first_send))
            await started.wait()
            await policy(self.scope(), second_receive, second_send)
            release.set()
            await first_task
            return app_calls, first_sent, second_sent

        app_calls, first_sent, second_sent = asyncio.run(run())
        self.assertEqual(app_calls, 1)
        self.assertEqual(self.status(first_sent), 200)
        self.assertEqual(self.status(second_sent), 503)

    def test_unsupported_realtime_websocket_is_closed_before_litellm(self):
        app_called = []

        async def app(scope, receive, send):
            app_called.append(True)
            await send({"type": "websocket.accept"})

        calls, reads, _, sent = self.run_policy(
            [],
            scope=self.scope(scope_type="websocket", path="/v1/realtime"),
            app=app,
        )
        self.assertEqual(calls, 0)
        self.assertEqual(reads, 0)
        self.assertFalse(app_called)
        self.assertEqual(sent, [{"type": "websocket.close", "code": 1008}])

    def test_non_http_scope_passes_through(self):
        sent = []
        app_called = []

        async def app(scope, receive, send):
            app_called.append(scope["type"])
            await send({"type": "websocket.accept"})

        calls, _, _, _ = self.run_policy(
            [],
            scope=self.scope(scope_type="websocket"),
            app=app,
        )
        self.assertEqual(calls, 1)
        self.assertEqual(app_called, ["websocket"])


if __name__ == "__main__":
    unittest.main()
