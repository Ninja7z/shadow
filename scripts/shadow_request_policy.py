"""Bound and narrow the request surface before LiteLLM parses request bodies.

Shadow supports JSON-based inference APIs. Multipart uploads are not part of the
supported gateway surface, and the LiteLLM Community body-size setting is an
Enterprise-only feature. This ASGI wrapper supplies the missing local boundary.
"""
from __future__ import annotations

import asyncio
import json
import time
from collections.abc import Awaitable, Callable
from typing import Any

ASGIApp = Callable[
    [
        dict[str, Any],
        Callable[..., Awaitable[dict[str, Any]]],
        Callable[..., Awaitable[None]],
    ],
    Awaitable[None],
]

MAX_REQUEST_BODY_BYTES = 32 * 1024 * 1024
MAX_REQUEST_BODY_CHUNKS = 8192
MAX_REQUEST_TRAILER_MESSAGES = 16
MAX_REQUEST_TRAILER_FIELDS = 128
MAX_REQUEST_TRAILER_BYTES = 64 * 1024
MAX_CONCURRENT_BUFFERED_REQUESTS = 8
BODY_READ_IDLE_TIMEOUT_SECONDS = 15.0
BODY_READ_TOTAL_TIMEOUT_SECONDS = 90.0
BUFFER_QUEUE_TIMEOUT_SECONDS = 5.0

_UNSUPPORTED_ROUTE_PREFIXES = (
    ("files",),
    ("batches",),
    ("skills",),
    ("skill-hub",),
    ("guardrails",),
    ("apply_guardrail",),
    ("mcp",),
    ("mcp-rest",),
    ("oauth",),
    ("authorize",),
    ("token",),
    ("callback",),
    ("register",),
    ("revoke",),
    ("introspect",),
    (".well-known",),
    ("agents",),
    ("agent",),
    ("a2a",),
    ("vector_stores",),
    ("vector_store",),
    ("indexes",),
    ("tool",),
    ("tools",),
    ("search_tools",),
    ("policies",),
    ("policy",),
    ("test_policies_and_guardrails",),
    ("realtime",),
    ("v1", "files"),
    ("v1", "batches"),
    ("v1", "skills"),
    ("openai", "files"),  # Azure's /azure/openai/files route family.
    (".well-known", "agent-skills"),
    (".well-known", "skills"),
)


def is_unsupported_resource_path(path: str) -> bool:
    """Keep LiteLLM file, batch, skill and guardrail admin APIs outside inference."""
    parts = tuple(part for part in path.split("/") if part)
    for prefix in _UNSUPPORTED_ROUTE_PREFIXES:
        width = len(prefix)
        if width == 1 and any(part == prefix[0] for part in parts):
            return True
        if width > 1 and any(
            parts[index : index + width] == prefix
            for index in range(len(parts) - width + 1)
        ):
            return True
    return False


class ShadowRequestPolicy:
    """ASGI guard that rejects multipart and bounds request-body buffering."""

    def __init__(
        self,
        app: ASGIApp,
        *,
        max_request_body_bytes: int = MAX_REQUEST_BODY_BYTES,
        max_request_body_chunks: int = MAX_REQUEST_BODY_CHUNKS,
        max_concurrent_requests: int = MAX_CONCURRENT_BUFFERED_REQUESTS,
        read_idle_timeout_seconds: float = BODY_READ_IDLE_TIMEOUT_SECONDS,
        read_total_timeout_seconds: float = BODY_READ_TOTAL_TIMEOUT_SECONDS,
        queue_timeout_seconds: float = BUFFER_QUEUE_TIMEOUT_SECONDS,
    ) -> None:
        if max_request_body_bytes <= 0:
            raise ValueError("max_request_body_bytes must be positive")
        if max_request_body_chunks <= 0:
            raise ValueError("max_request_body_chunks must be positive")
        if max_concurrent_requests <= 0:
            raise ValueError("max_concurrent_requests must be positive")
        self.app = app
        self.max_request_body_bytes = max_request_body_bytes
        self.max_request_body_chunks = max_request_body_chunks
        self.read_idle_timeout_seconds = read_idle_timeout_seconds
        self.read_total_timeout_seconds = read_total_timeout_seconds
        self.queue_timeout_seconds = queue_timeout_seconds
        self._body_slots = asyncio.Semaphore(max_concurrent_requests)

    async def __call__(self, scope, receive, send) -> None:
        scope_type = scope.get("type")
        if scope_type == "websocket":
            if is_unsupported_resource_path(scope.get("path", "")):
                await send({"type": "websocket.close", "code": 1008})
                return
            await self.app(scope, receive, send)
            return
        if scope_type != "http":
            await self.app(scope, receive, send)
            return

        headers: dict[bytes, list[bytes]] = {}
        for name, value in scope.get("headers", []):
            headers.setdefault(name.lower(), []).append(value)

        content_types = headers.get(b"content-type", [])
        if any(
            value.split(b";", 1)[0].strip().lower() == b"multipart/form-data"
            for value in content_types
        ):
            await self._reject(
                scope,
                send,
                415,
                "multipart_not_supported",
                "Shadow disables multipart/form-data uploads. File-upload endpoints are not part of the supported gateway surface.",
            )
            return

        if is_unsupported_resource_path(scope.get("path", "")):
            await self._reject(
                scope,
                send,
                404,
                "unsupported_endpoint",
                "Administrative, orchestration and resource endpoints are not part of Shadow's supported inference API.",
            )
            return

        content_encodings = headers.get(b"content-encoding", [])
        if any(value.strip().lower() not in (b"", b"identity") for value in content_encodings):
            await self._reject(
                scope,
                send,
                415,
                "content_encoding_not_supported",
                "Shadow accepts uncompressed request bodies only.",
            )
            return

        # HTTP Content-Length is 1*DIGIT. Python's int() also accepts signs,
        # underscores and surrounding whitespace, so normalize only HTTP OWS
        # at the edges and validate the byte representation before conversion.
        content_lengths = [value.strip(b" \t") for value in headers.get(b"content-length", [])]
        if len(content_lengths) > 1:
            await self._reject(
                scope,
                send,
                400,
                "invalid_content_length",
                "Multiple Content-Length headers are not accepted.",
            )
            return
        if content_lengths:
            raw_length = content_lengths[0]
            if not raw_length or any(byte < 48 or byte > 57 for byte in raw_length):
                await self._reject(
                    scope,
                    send,
                    400,
                    "invalid_content_length",
                    "Content-Length must contain decimal digits only.",
                )
                return
            # Avoid converting a very long attacker-controlled decimal string
            # into an arbitrary-precision integer just to compare it to a small
            # configured limit.
            normalized_length = raw_length.lstrip(b"0") or b"0"
            maximum_length = str(self.max_request_body_bytes).encode("ascii")
            if len(normalized_length) > len(maximum_length) or (
                len(normalized_length) == len(maximum_length)
                and normalized_length > maximum_length
            ):
                await self._too_large(scope, send)
                return
            declared_length = int(normalized_length)
            if declared_length > self.max_request_body_bytes:
                await self._too_large(scope, send)
                return

        try:
            await asyncio.wait_for(self._body_slots.acquire(), timeout=self.queue_timeout_seconds)
        except TimeoutError:
            await self._reject(
                scope,
                send,
                503,
                "request_capacity_exceeded",
                "Shadow is at its request-body capacity. Retry the request shortly.",
                extra_headers=((b"retry-after", b"1"),),
            )
            return

        body_buffer = bytearray()
        trailing_messages: list[dict[str, Any]] = []
        body_chunks = 0
        total_bytes = 0
        body_complete = False
        expects_trailers = False
        trailer_messages = 0
        trailer_bytes = 0
        disconnected = False
        started_at = time.monotonic()
        try:
            while True:
                elapsed = time.monotonic() - started_at
                remaining = self.read_total_timeout_seconds - elapsed
                if remaining <= 0:
                    await self._reject(
                        scope,
                        send,
                        408,
                        "request_body_timeout",
                        "Request body was not received within Shadow's time limit.",
                    )
                    return
                try:
                    message = await asyncio.wait_for(
                        receive(),
                        timeout=min(self.read_idle_timeout_seconds, remaining),
                    )
                except TimeoutError:
                    await self._reject(
                        scope,
                        send,
                        408,
                        "request_body_timeout",
                        "Request body stalled before completion.",
                    )
                    return

                if not isinstance(message, dict) or not isinstance(message.get("type"), str):
                    await self._reject(
                        scope,
                        send,
                        400,
                        "invalid_asgi_request_message",
                        "Shadow received a malformed ASGI request message.",
                    )
                    return
                message_type = message["type"]
                if message_type == "http.disconnect":
                    disconnected = True
                    break

                if message_type == "http.request":
                    if body_complete:
                        await self._reject(
                            scope,
                            send,
                            400,
                            "unexpected_request_message",
                            "Shadow received a body fragment after the request body was complete.",
                        )
                        return
                    more_body = message.get("more_body", False)
                    more_trailers = message.get("more_trailers", False)
                    if not isinstance(more_body, bool) or not isinstance(more_trailers, bool):
                        await self._reject(
                            scope,
                            send,
                            400,
                            "invalid_asgi_request_message",
                            "ASGI request completion flags must be booleans.",
                        )
                        return
                    body_chunks += 1
                    if body_chunks > self.max_request_body_chunks:
                        await self._reject(
                            scope,
                            send,
                            400,
                            "request_body_too_fragmented",
                            "Request body arrived in too many fragments.",
                        )
                        return

                    chunk = message.get("body", b"")
                    if not isinstance(chunk, bytes):
                        await self._reject(
                            scope,
                            send,
                            400,
                            "invalid_request_body",
                            "ASGI request body chunks must be byte strings.",
                        )
                        return
                    total_bytes += len(chunk)
                    if total_bytes > self.max_request_body_bytes:
                        await self._too_large(scope, send)
                        return
                    body_buffer.extend(chunk)

                    if not more_body:
                        body_complete = True
                        expects_trailers = more_trailers
                        if not expects_trailers:
                            break
                    continue

                if message_type == "http.request.trailers":
                    more_trailers = message.get("more_trailers", False)
                    if not body_complete or not expects_trailers or not isinstance(more_trailers, bool):
                        await self._reject(
                            scope,
                            send,
                            400,
                            "invalid_request_trailers",
                            "Request trailers must follow a complete body that declared trailers.",
                        )
                        return
                    trailer_messages += 1
                    trailer_headers = []
                    trailer_headers_too_many = False
                    try:
                        trailer_header_iter = iter(message.get("headers", []))
                    except TypeError:
                        await self._reject(
                            scope,
                            send,
                            400,
                            "invalid_request_trailers",
                            "Request trailer headers must be an iterable of name/value pairs.",
                        )
                        return
                    for field in trailer_header_iter:
                        if len(trailer_headers) >= MAX_REQUEST_TRAILER_FIELDS:
                            trailer_headers_too_many = True
                            break
                        try:
                            name, value = field
                        except (TypeError, ValueError):
                            await self._reject(
                                scope,
                                send,
                                400,
                                "invalid_request_trailers",
                                "Request trailer fields must contain a name and value.",
                            )
                            return
                        if not isinstance(name, bytes) or not isinstance(value, bytes):
                            await self._reject(
                                scope,
                                send,
                                400,
                                "invalid_request_trailers",
                                "Request trailer names and values must be byte strings.",
                            )
                            return
                        trailer_headers.append((name, value))
                    trailer_bytes += sum(
                        len(name) + len(value) + 4 for name, value in trailer_headers
                    )
                    if (
                        trailer_headers_too_many
                        or trailer_messages > MAX_REQUEST_TRAILER_MESSAGES
                        or trailer_bytes > MAX_REQUEST_TRAILER_BYTES
                    ):
                        await self._reject(
                            scope,
                            send,
                            431,
                            "request_trailers_too_large",
                            "Request trailers exceed Shadow's message, field or size limit.",
                        )
                        return
                    replay_trailers = dict(message)
                    replay_trailers["headers"] = trailer_headers
                    trailing_messages.append(replay_trailers)
                    if not more_trailers:
                        break
                    continue

                await self._reject(
                    scope,
                    send,
                    400,
                    "unexpected_request_message",
                    "Shadow received an unsupported ASGI request message.",
                )
                return

            if disconnected:
                return

            body_pending = True
            trailing_index = 0

            async def replay_receive():
                nonlocal body_pending, trailing_index
                if body_pending:
                    body_pending = False
                    body = bytes(body_buffer)
                    body_buffer.clear()
                    message = {
                        "type": "http.request",
                        "body": body,
                        "more_body": False,
                    }
                    if expects_trailers:
                        message["more_trailers"] = True
                    return message
                if trailing_index < len(trailing_messages):
                    message = trailing_messages[trailing_index]
                    trailing_index += 1
                    return message
                return await receive()

            await self.app(scope, replay_receive, send)
        finally:
            body_buffer.clear()
            trailing_messages.clear()
            self._body_slots.release()

    async def _too_large(self, scope, send) -> None:
        limit_mb = self.max_request_body_bytes // (1024 * 1024)
        await self._reject(
            scope,
            send,
            413,
            "request_too_large",
            f"Request body exceeds Shadow's {limit_mb} MiB limit.",
        )

    @staticmethod
    async def _reject(
        scope,
        send,
        status_code: int,
        error_code: str,
        message: str,
        *,
        extra_headers: tuple[tuple[bytes, bytes], ...] = (),
    ) -> None:
        body = json.dumps(
            {
                "error": {
                    "message": message,
                    "type": "invalid_request_error",
                    "param": None,
                    "code": error_code,
                }
            },
            separators=(",", ":"),
        ).encode("utf-8")
        headers = [
            (b"content-type", b"application/json"),
            (b"content-length", str(len(body)).encode("ascii")),
            *extra_headers,
        ]
        if scope.get("http_version") == "1.1":
            headers.append((b"connection", b"close"))
        await send({"type": "http.response.start", "status": status_code, "headers": headers})
        await send({"type": "http.response.body", "body": body, "more_body": False})
