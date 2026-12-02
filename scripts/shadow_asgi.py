"""Factories used by Uvicorn after LiteLLM has loaded its configuration."""
from __future__ import annotations

from shadow_request_policy import ShadowRequestPolicy


def create_app():
    # LiteLLM's Click startup has already loaded the private YAML before Uvicorn
    # resolves this factory string. Importing here reuses that configured module.
    from litellm.proxy.proxy_server import app as litellm_app

    return ShadowRequestPolicy(litellm_app)


def create_worker_app():
    # Preserve LiteLLM's worker logging and Rust-forward setup, then place the
    # same Shadow request policy outside the resulting ASGI application.
    from litellm_cli.main import proxy_worker_app

    return ShadowRequestPolicy(proxy_worker_app())
