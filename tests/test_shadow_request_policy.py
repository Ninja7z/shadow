from __future__ import annotations

import asyncio
import sys
import unittest
from pathlib import Path

SCRIPTS = Path(__file__).resolve().parents[1] / "scripts"
sys.path.insert(0, str(SCRIPTS))
from shadow_request_policy import ShadowRequestPolicy  # noqa: E402


class ShadowRequestPolicyTests(unittest.TestCase):
    def scope(self, headers=(), *, method="POST", scope_type="http"):
        return {
            "type": scope_type,
            "method": method,
            "path": "/v1/chat/completions",
            "http_version": "1.1",
            "headers": list(headers),
        }

    def run_policy(self, policy, scope, messages, app):
        async def run():
            pending = list(messages)
            reads = 0
            sent = []

            async def receive():
                nonlocal reads
                reads += 1
                if pending:
                    return pending.pop(0)
                return {"type": "http.disconnect"}

            async def send(message):
                sent.append(message)

            await policy(scope, receive, send)
            return sent, reads, pending

        return asyncio.run(run())

    def test_multipart_is_rejected_before_body_read_or_fastapi_parser(self):
        called = []

        async def app(scope, receive, send):
            called.append(True)

        policy = ShadowRequestPolicy(app, max_request_body_bytes=16)
        sent, reads, _ = self.run_policy(
            policy,
            self.scope([(b"content-type", b"multipart/form-data; boundary=abc")]),
            [{"type": "http.request", "body": b"file", "more_body": False}],
            app,
        )
        self.assertEqual(sent[0]["status"], 415)
        self.assertEqual(reads, 0)
        self.assertEqual(called, [])

    def test_non_identity_content_encoding_is_rejected(self):
        async def app(scope, receive, send):
            self.fail("compressed body reached the LiteLLM app")

        policy = ShadowRequestPolicy(app, max_request_body_bytes=16)
        sent, reads, _ = self.run_policy(
            policy,
            self.scope([(b"content-encoding", b"gzip")]),
            [{"type": "http.request", "body": b"compressed", "more_body": False}],
            app,
        )
        self.assertEqual(sent[0]["status"], 415)
        self.assertEqual(reads, 0)

    def test_declared_oversize_body_is_rejected_without_reading(self):
        async def app(scope, receive, send):
            self.fail("oversize request reached the LiteLLM app")

        policy = ShadowRequestPolicy(app, max_request_body_bytes=8)
        sent, reads, _ = self.run_policy(
            policy,
            self.scope([(b"content-length", b"9")]),
            [{"type": "http.request", "body": b"123456789", "more_body": False}],
            app,
        )
        self.assertEqual(sent[0]["status"], 413)
        self.assertEqual(reads, 0)

    def test_streamed_oversize_body_is_rejected_before_forwarding(self):
        called = []

        async def app(scope, receive, send):
            called.append(True)

        policy = ShadowRequestPolicy(app, max_request_body_bytes=8)
        messages = [
            {"type": "http.request", "body": b"12345", "more_body": True},
            {"type": "http.request", "body": b"6789", "more_body": False},
        ]
        sent, reads, _ = self.run_policy(policy, self.scope(), messages, app)
        self.assertEqual(sent[0]["status"], 413)
        self.assertEqual(reads, 2)
        self.assertEqual(called, [])

    def test_small_json_body_and_streamed_response_are_preserved(self):
        observed = []

        async def app(scope, receive, send):
            body = bytearray()
            while True:
                message = await receive()
                self.assertEqual(message["type"], "http.request")
                body.extend(message.get("body", b""))
                if not message.get("more_body", False):
                    break
            observed.append(bytes(body))
            await send({"type": "http.response.start", "status": 200, "headers": [(b"content-type", b"text/event-stream")]})
            await send({"type": "http.response.body", "body": b"data: one\n\n", "more_body": True})
            await send({"type": "http.response.body", "body": b"data: two\n\n", "more_body": False})

        policy = ShadowRequestPolicy(app, max_request_body_bytes=32)
        sent, reads, _ = self.run_policy(
            policy,
            self.scope([(b"content-type", b"application/json"), (b"content-length", b"7")]),
            [
                {"type": "http.request", "body": b'{"x":', "more_body": True},
                {"type": "http.request", "body": b"1}", "more_body": False},
            ],
            app,
        )
        self.assertEqual(observed, [b'{"x":1}'])
        self.assertEqual(sent[0]["status"], 200)
        self.assertEqual(sent[1]["body"], b"data: one\n\n")
        self.assertEqual(sent[2]["body"], b"data: two\n\n")
        self.assertGreaterEqual(reads, 2)

    def test_conflicting_content_length_headers_are_rejected(self):
        async def app(scope, receive, send):
            self.fail("conflicting Content-Length reached LiteLLM")

        policy = ShadowRequestPolicy(app, max_request_body_bytes=32)
        sent, reads, _ = self.run_policy(
            policy,
            self.scope([(b"content-length", b"2"), (b"content-length", b"3")]),
            [],
            app,
        )
        self.assertEqual(sent[0]["status"], 400)
        self.assertEqual(reads, 0)

    def test_capacity_returns_503_without_forwarding_when_all_slots_are_busy(self):
        async def run():
            started = asyncio.Event()
            release = asyncio.Event()
            app_calls = 0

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
            first_messages = [{"type": "http.request", "body": b"{}", "more_body": False}]
            first_sent = []

            async def first_receive():
                return first_messages.pop(0) if first_messages else {"type": "http.disconnect"}

            async def first_send(message):
                first_sent.append(message)

            first_task = asyncio.create_task(policy(self.scope(), first_receive, first_send))
            await started.wait()

            second_messages = [{"type": "http.request", "body": b"{}", "more_body": False}]
            second_sent = []

            async def second_receive():
                return second_messages.pop(0) if second_messages else {"type": "http.disconnect"}

            async def second_send(message):
                second_sent.append(message)

            await policy(self.scope(), second_receive, second_send)
            release.set()
            await first_task
            return app_calls, first_sent, second_sent

        app_calls, first_sent, second_sent = asyncio.run(run())
        self.assertEqual(app_calls, 1)
        self.assertEqual(first_sent[0]["status"], 200)
        self.assertEqual(second_sent[0]["status"], 503)

    def test_non_http_scope_is_passed_through(self):
        called = []

        async def app(scope, receive, send):
            called.append(scope["type"])

        policy = ShadowRequestPolicy(app)

        async def run():
            await policy({"type": "lifespan"}, None, None)

        asyncio.run(run())
        self.assertEqual(called, ["lifespan"])


if __name__ == "__main__":
    unittest.main()
