# Shadow API Gateway

Shadow runs a local LiteLLM Proxy and exposes one API for model clients. Each clone uses its own credentials, local configuration and provider accounts.

## Default endpoints

The gateway binds to 127.0.0.1:4000 by default.

| Protocol | Endpoint | Typical clients |
|---|---|---|
| OpenAI-compatible base URL | http://127.0.0.1:4000/v1 | OpenCode, Cline, Continue, Kilo Code, Aider |
| OpenAI Chat Completions | http://127.0.0.1:4000/v1/chat/completions | OpenAI-compatible clients |
| OpenAI Responses | http://127.0.0.1:4000/v1/responses | Clients using Responses; verify upstream support |
| Anthropic Messages | http://127.0.0.1:4000/v1/messages | Claude Code and Anthropic-compatible clients |
| Model catalog | http://127.0.0.1:4000/v1/models | Model discovery |

For OpenAI-compatible clients, use the base URL ending in /v1. For Anthropic clients that append /v1/messages automatically, use the gateway root: http://127.0.0.1:4000.

## Authentication

Use the LITELLM_MASTER_KEY generated in the private .env file. This is the local gateway's administrative key, not an upstream provider key.

The supported setup is single-user and bound to loopback. Do not expose it to other machines or the internet using the master key. **Multi-user mode is currently unsupported:** do not configure `DATABASE_URL`/`database_url`, model access groups, or database-backed virtual keys/team scopes. The pinned LiteLLM access-group filter is not fail-closed when no group matches. Also, `general_settings.custom_auth` replaces LiteLLM’s normal API-key authentication callback and can bypass its common checks. Shadow blocks database authorization, non-empty access groups and custom-auth callbacks until an upstream fix is verified and dedicated authorization tests exist.

## Model aliases

The model aliases are generated from the local catalog and the credentials enabled by the owner of each installation. Query /v1/models and use the returned id exactly.

Common aliases include shadow-local, shadow-auto and shadow-custom-<id>. The actual available set depends on the local setup; no public document should assume the maintainer's private model inventory.

## Client setup

See [Client integrations](client-integrations.md) for fresh-clone recipes covering OpenCode, Cline, Continue, Kilo Code, Aider and Claude Code.

The provider catalog also includes [Inflection Pi 3.0 and Pi 3.1 Preview](inflection-pi-provider.md). Pi 3.1 tool calling is beta; both API routes require a funded Inflection workspace and stay out of automatic fallback.

## Protocol and feature compatibility

The gateway translates between client request formats and configured upstream providers where LiteLLM supports the route. Model capabilities are not universal. Tool calling, streaming, image input, reasoning, prompt caching, context limits and structured output must be checked per model and provider.

Keep fallback chains protocol-compatible. Do not assume that a model which accepts Chat Completions also supports every Anthropic Messages feature.

## Model API and MCP are separate

The model gateway is the LiteLLM HTTP API on port 4000. The Shadow MCP Hub is a separate tool-server component with its own configuration and credentials. A model API connection does not automatically configure MCP tools, and the MCP Hub does not provide model inference.

See [MCP Hub](mcp-hub.md) for its independent setup and security requirements.
