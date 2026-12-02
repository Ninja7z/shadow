"""Launch LiteLLM with Shadow's ASGI request boundary enabled."""
from __future__ import annotations

import os
import sys
from pathlib import Path
from types import ModuleType
from typing import Any

SCRIPT_DIR = Path(__file__).resolve().parent
LITELLM_APP = "litellm.proxy.proxy_server:app"
LITELLM_WORKER_APP = "litellm_cli.main:proxy_worker_app"


def prepare_worker_import_path() -> None:
    script_dir = str(SCRIPT_DIR)
    if script_dir not in sys.path:
        sys.path.insert(0, script_dir)
    existing = os.environ.get("PYTHONPATH", "")
    entries = [entry for entry in existing.split(os.pathsep) if entry]
    if script_dir not in entries:
        os.environ["PYTHONPATH"] = os.pathsep.join([script_dir, *entries])


def install_shadow_uvicorn_guard(uvicorn_module: ModuleType) -> None:
    """Wrap only LiteLLM's normal and worker ASGI entrypoints."""
    current = uvicorn_module.run
    if getattr(current, "_shadow_request_policy_installed", False):
        return

    original_run = current

    def shadow_run(*args: Any, **kwargs: Any):
        positional = list(args)
        app_target = kwargs.get("app")
        positional_app = bool(positional and app_target is None)
        if positional_app:
            app_target = positional[0]

        replacements = {
            LITELLM_APP: "shadow_asgi:create_app",
            LITELLM_WORKER_APP: "shadow_asgi:create_worker_app",
        }
        replacement = replacements.get(app_target)
        if replacement is not None:
            if positional_app:
                positional[0] = replacement
            else:
                kwargs["app"] = replacement
            kwargs["factory"] = True

        return original_run(*positional, **kwargs)

    shadow_run._shadow_request_policy_installed = True
    uvicorn_module.run = shadow_run


def main() -> None:
    prepare_worker_import_path()
    import uvicorn

    install_shadow_uvicorn_guard(uvicorn)
    from litellm_cli.main import proxy_server

    proxy_server()


if __name__ == "__main__":
    main()
