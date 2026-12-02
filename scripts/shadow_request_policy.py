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
MAX_CONCURRENT_BUFFERED_REQUESTS = 8
BODY_READ_IDLE_TIMEOUT_SECONDS = 15.0
BODY_READ_TOTAL_TIMEOUT_SECONDS = 90.0
BUFFER_QUEUE_TIMEOUT_SECONDS = 5.0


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
        if scope.get("type") != "http":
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

        content_lengths = headers.get(b"content-length", [])
        if len(set(content_lengths)) > 1:
            await self._reject(
                scope,
                send,
                400,
                "invalid_content_length",
                "Conflicting Content-Length headers are not accepted.",
            )
            return
        if content_lengths:
            try:
                declared_length = int(content_lengths[0].decode("ascii"))
            except (ValueError, UnicodeDecodeError):
                await self._reject(
                    scope,
                    send,
                    400,
                    "invalid_content_length",
                    "Content-Length must be a non-negative integer.",
                )
                return
            if declared_length < 0:
                await self._reject(
                    scope,
                    send,
                    400,
                    "invalid_content_length",
                    "Content-Length must be a non-negative integer.",
                )
                return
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
        expects_trailers = False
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

                message_type = message.get("type")
                if message_type == "http.disconnect":
                    disconnected = True
                    break

                if message_type == "http.request":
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
                    total_bytes += len(chunk)
                    if total_bytes > self.max_request_body_bytes:
                        await self._too_large(scope, send)
                        return
                    body_buffer.extend(chunk)

                    if not message.get("more_body", False):
                        expects_trailers = bool(message.get("more_trailers", False))
                        if not expects_trailers:
                            break
                    continue

                if message_type == "http.request.trailers":
                    trailing_messages.append(message)
                    if not message.get("more_trailers", False):
                        break
                    continue

                trailing_messages.append(message)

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
