from __future__ import annotations

import importlib.util
import unittest
from pathlib import Path
from types import SimpleNamespace

MODULE = Path(__file__).resolve().parents[1] / "scripts" / "shadow_litellm.py"
SPEC = importlib.util.spec_from_file_location("shadow_litellm_runner", MODULE)
assert SPEC and SPEC.loader
runner = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(runner)


class FakeUvicorn:
    def __init__(self):
        self.calls = []

    def run(self, *args, **kwargs):
        self.calls.append((args, kwargs))


class ShadowLiteLLMRunnerTests(unittest.TestCase):
    def test_single_worker_app_is_replaced_with_shadow_guard_factory(self):
        uvicorn = FakeUvicorn()
        runner.install_shadow_uvicorn_guard(uvicorn)
        uvicorn.run(app=runner.LITELLM_APP, host="127.0.0.1", port=4000)
        args, kwargs = uvicorn.calls[0]
        self.assertEqual(kwargs["app"], "shadow_asgi:create_app")
        self.assertIs(kwargs["factory"], True)
        self.assertEqual(kwargs["host"], "127.0.0.1")

    def test_multiworker_app_is_replaced_with_guarded_worker_factory(self):
        uvicorn = FakeUvicorn()
        runner.install_shadow_uvicorn_guard(uvicorn)
        uvicorn.run(app=runner.LITELLM_WORKER_APP, factory=True, workers=2)
        _, kwargs = uvicorn.calls[0]
        self.assertEqual(kwargs["app"], "shadow_asgi:create_worker_app")
        self.assertIs(kwargs["factory"], True)
        self.assertEqual(kwargs["workers"], 2)

    def test_unrelated_uvicorn_apps_are_not_rewritten(self):
        uvicorn = FakeUvicorn()
        runner.install_shadow_uvicorn_guard(uvicorn)
        uvicorn.run(app="unrelated.app:app")
        _, kwargs = uvicorn.calls[0]
        self.assertEqual(kwargs["app"], "unrelated.app:app")
        self.assertNotIn("factory", kwargs)

    def test_guard_installation_is_idempotent(self):
        uvicorn = FakeUvicorn()
        runner.install_shadow_uvicorn_guard(uvicorn)
        guarded = uvicorn.run
        runner.install_shadow_uvicorn_guard(uvicorn)
        self.assertIs(uvicorn.run, guarded)


if __name__ == "__main__":
    unittest.main()
