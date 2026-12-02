# LiteLLM request-surface review — 2026-12-01

## Scope

Reviewed the exact managed runtime used by Shadow: LiteLLM 1.111.0, FastAPI/Starlette and python-multipart, plus the generated single-user configuration and the supported startup path. This is a local-gateway risk review, not a claim that the entire upstream LiteLLM proxy is vulnerability-free.

## Findings

- LiteLLM registers its OpenAI file router, including `POST /v1/files`, in the normal proxy app. The create-file handler uses `UploadFile` and requires `user_api_key_auth`; the Shadow master key is deliberately a proxy-admin token. The route therefore exists in the community app and is reachable by a holder of the local master key, despite file upload not being part of Shadow's supported product surface.
- LiteLLM 1.111.0's global `max_request_size_mb` is conditional on `premium_user is True`; on the Community build `RequestBodyDecompressionMiddleware` receives no global cap. Its small route-specific limits do not cover `/v1/files`.
- The file endpoint's `max_file_size_mb` and `max_batch_file_size_mb` checks occur after Starlette has parsed the multipart body into an `UploadFile`. Starlette's `max_part_size` constrains non-file form fields, not the full size of streamed file parts. These downstream settings alone do not prevent temporary spool-file exhaustion.
- The app also includes optional file/image/audio/skill endpoints that rely on multipart parsing. Shadow clients and documented gateway flows send JSON for Chat Completions, Responses and Anthropic Messages; multipart uploads are not required for the supported inference contract.
- The `RouteChecks` `allowed_routes` / `admin_only_routes` configuration path is also marked Enterprise-only. A YAML allowlist is not an effective Community-mode mitigation for the master-key admin identity.

## Shadow mitigation

The supported `shadow.py start` path now launches LiteLLM through `scripts/shadow_litellm.py`, which redirects Uvicorn's normal and multi-worker ASGI app factories to `ShadowRequestPolicy`. The policy executes outside LiteLLM/FastAPI, before route authentication and parsing:

- Reject every `multipart/form-data` request with HTTP 415 before `receive()` is called. That means python-multipart and Starlette's multipart parser are not reached from the supported network listener.
- Reject request `Content-Encoding` other than `identity`, avoiding unbounded decompression before route handling.
- Reject conflicting/invalid Content-Length and bodies over 32 MiB with 400/413. Chunked bodies are counted as they arrive, not just trusted by header; a request is also rejected after 8,192 ASGI body fragments to prevent tiny-chunk CPU/object overhead.
- Coalesce the accepted body into one byte buffer before passing it to LiteLLM, then release the staging buffer as soon as it is replayed. Bound simultaneous in-flight request bodies to eight per worker, with a five-second queue, 15-second idle read timeout and 90-second total body-read timeout. This caps transient memory use and prevents a stalled body from tying up unbounded resources.
- Pass the buffered ASGI receive messages through unchanged and preserve response `send()` events, including streaming SSE responses. Non-HTTP scopes such as lifespan and WebSocket are passed through.

The global policy is intentionally conservative: file uploads and compressed inbound bodies are not supported. JSON-based model requests remain supported up to 32 MiB. The wrapper does not change provider routing, API-key authentication, the loopback bind, or the stable CLI protocol surface.

## Verification

- Unit tests cover multipart rejection before body consumption, compressed-body rejection, conflicting Content-Length, early and chunked 413 responses, JSON pass-through, streaming response chunk preservation, and Uvicorn factory wrapping for single/multi-worker mode.
- The release-gate provider/protocol E2E starts the real LiteLLM 1.111.0 runtime through the Shadow wrapper. It asserts HTTP 415 for multipart and HTTP 413 for an oversized Content-Length before it exercises OpenAI and Anthropic request/stream bridges against local mock upstreams.
- The release tarball gate asserts that the three security runner modules and `CHANGELOG.md` are present in the actual installed package.

## Residual considerations

This is a local, single-user gateway and remains bound to `127.0.0.1`. Do not expose the listener publicly or share the master key. A user who deliberately launches the underlying `litellm` executable directly bypasses Shadow's wrapper; the supported and documented start command is `python scripts/shadow.py start` (or the installed Shadow CLI). The wrapper is therefore a product-level guardrail, not a replacement for host security or an upstream LiteLLM fix.
