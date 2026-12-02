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
- Reject duplicate or malformed Content-Length values with 400. The value must contain decimal ASCII digits after trimming only HTTP optional whitespace; signs, underscores and embedded whitespace are invalid. Very long decimal strings are compared to the configured cap before integer conversion. Bodies over 32 MiB are rejected with 413. Chunked bodies are counted as they arrive, not just trusted by header; a request is also rejected after 8,192 ASGI body fragments to prevent tiny-chunk CPU/object overhead.
- Coalesce the accepted body into one byte buffer before passing it to LiteLLM, then release the staging buffer as soon as it is replayed. Bound simultaneous in-flight request bodies to eight per worker, with a five-second queue, 15-second idle read timeout and 90-second total body-read timeout. This caps transient memory use and prevents a stalled body from tying up unbounded resources.
- Bound optional request-trailer messages to 16 and their aggregate fields to 64 KiB, while preserving valid trailer messages after the coalesced body. Reject unknown HTTP receive-message types instead of accumulating unrecognized events. Pass response `send()` events through unchanged, including streaming SSE responses. Non-HTTP scopes such as lifespan and WebSocket are passed through.

The global policy is intentionally conservative: file, batch, skill and guardrail administration APIs, multipart uploads and compressed inbound bodies are not supported. JSON-based model requests remain supported up to 32 MiB. The wrapper does not change provider routing, API-key authentication, the loopback bind, or the stable CLI protocol surface.

## Verification

- Unit tests cover multipart rejection before body consumption, compressed-body rejection, malformed/duplicate Content-Length (including a 10,000-digit value), early and chunked 413 responses, bounded and correctly ordered request trailer messages/fields/bytes, malformed body/trailer frame rejection, unknown receive-event rejection, unsupported file/batch/skill/guardrail route denial (including provider-prefixed paths) and JSON pass-through, streaming response chunk preservation, cancellation/exception cleanup of request capacity, and Uvicorn factory wrapping for single/multi-worker mode.
- The release-gate provider/protocol E2E starts the real LiteLLM 1.111.0 runtime through the Shadow wrapper. It asserts HTTP 415 for multipart, HTTP 404 for file/batch/skill/guardrail resource routes, and HTTP 413 for an oversized Content-Length before it exercises OpenAI and Anthropic request/stream bridges against local mock upstreams.
- The release tarball gate asserts that the three security runner modules and `CHANGELOG.md` are present in the actual installed package.

## Residual considerations

This is a local, single-user gateway and remains bound to `127.0.0.1`. Do not expose the listener publicly or share the master key. A user who deliberately launches the underlying `litellm` executable directly bypasses Shadow's wrapper; the supported and documented start command is `python scripts/shadow.py start` (or the installed Shadow CLI). The wrapper is therefore a product-level guardrail, not a replacement for host security or an upstream LiteLLM fix.

## Follow-up hardening — 2026-12-02

- File/batch/skill resource paths are now rejected with HTTP 404 before LiteLLM authentication, storage or provider routing. This includes `GET`/`DELETE`/content operations on `/v1/files`, `/{provider}/v1/files`, `/v1/batches`, `/{provider}/v1/batches`, Anthropic `/v1/skills`, `/.well-known/agent-skills` and `/skill-hub/skills` routes. `POST /v1/files` with multipart retains its earlier HTTP 415 response, before the body is consumed.
- LiteLLM's Agent Skills discovery routes are mounted without route-level auth but gated by `litellm.public_skills_index`, which defaults to false upstream. Shadow now sets it explicitly false in the starter/generated config, normalizes old configs to false, and fails closed if a user tries to enable it.
- LiteLLM 1.111.0 also reads top-level `guardrails` during router initialization. Shadow previously rejected only `litellm_settings.guardrails`, leaving a second configuration path that could initialize custom Python guardrails. The validator now rejects every non-empty top-level `guardrails` list. The mounted admin API includes `/guardrails/test_custom_code`, which accepts custom source and executes it inside LiteLLM's custom-code sandbox; `/guardrails`, `/v2/guardrails` and `/apply_guardrail` routes are denied before LiteLLM authentication or execution.
- A focused scan of the installed Python runtime found zero `pickle.load/loads` call sites in the app/runtime packages. The only `yaml.load` call in LiteLLM's proxy runtime passes `_OpenAPISafeLoader`, a subclass of `yaml.SafeLoader`; it is not the unsafe default constructor. The remaining `exec` statements are in custom guardrail support and are excluded from Shadow's supported configuration and route surface as described above.

The request-boundary review found two additional edge cases and closed them in the implementation:

- `Content-Length` now follows the HTTP `1*DIGIT` grammar after trimming only outer SP/HTAB. Signs, underscores, embedded whitespace, commas, empty values and any duplicate field are rejected before body reading. A decimal string is compared to the configured 32 MiB limit by length/lexical order before integer conversion, so a very long digit string cannot trigger an expensive arbitrary-precision conversion.
- The middleware preserves the optional `http.request.trailers` message path for compatibility, but caps it at 16 messages, 128 fields per message and 64 KiB of aggregate header bytes. Fields are counted incrementally; malformed byte-string pairs and unknown HTTP receive-message types are rejected instead of appended to an unbounded staging list. Normal body-plus-trailer replay remains covered.
- Request-capacity cleanup is now regression-tested when body reading is cancelled and when the downstream ASGI app raises. In both cases a subsequent request can acquire the single available slot.

The core ASGI HTTP receive contract describes `http.request` body events and `http.disconnect`; request trailers are not part of the core HTTP receive event described by the specification. Shadow therefore treats the trailer path as optional compatibility behavior and keeps it tightly bounded. See the [ASGI HTTP message format](https://asgi.readthedocs.io/en/latest/specs/www.html) and [ASGI extension documentation](https://asgi.readthedocs.io/en/latest/extensions.html).

Verification on the Mint host (2026-12-02): the complete Python suite passed (237 tests), the complete Node suite passed (105 tests), both example config validators passed, third-party notice coverage passed, Python syntax checks passed, and `npm pack --dry-run` included the changelog and all three request-boundary modules. The real LiteLLM provider/runtime integration and cross-platform five-client matrix remain CI gates, not local Live USB operations.
