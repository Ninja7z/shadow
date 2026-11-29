#!/usr/bin/env python3
"""Validate every public provider catalog entry against the pinned LiteLLM adapter resolver.

This is an offline/static check. It does not contact provider APIs, validate credentials,
claim tool support, or infer commercial permissions from the Gateway's MIT license.
"""
from __future__ import annotations

import re
import sys
from importlib.metadata import version
from pathlib import Path
from urllib.parse import urlparse

import yaml
from litellm import get_llm_provider

ROOT = Path(__file__).resolve().parents[1]
CATALOG = ROOT / "config" / "providers.catalog.yaml"
ENV_NAME = re.compile(r"^[A-Z][A-Z0-9_]*$")
PROVIDER_ID = re.compile(r"^[a-z][a-z0-9-]*$")
MODEL_ALIAS = re.compile(r"^[a-z][a-z0-9-]*$")
SECRET_LIKE = re.compile(r"(?:sk-[A-Za-z0-9_-]{8,}|bearer\s|api[_-]?key\s*[:=]|password\s*[:=])", re.I)
PLACEHOLDER = re.compile(r"\$\{([A-Z][A-Z0-9_]*)\}")


def validate_catalog(path: Path = CATALOG) -> list[str]:
    errors: list[str] = []
    try:
        document = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    except (OSError, yaml.YAMLError) as exc:
        return [f"cannot read provider catalog: {type(exc).__name__}"]

    providers = document.get("providers") if isinstance(document, dict) else None
    if not isinstance(providers, list) or not providers:
        return ["providers must be a non-empty list"]

    ids: set[str] = set()
    aliases: set[str] = set()
    resolved: list[str] = []

    if len(providers) < 2 or [item.get("id") for item in providers[:2] if isinstance(item, dict)] != ["openai", "anthropic"]:
        errors.append("provider priority must begin with OpenAI, then Anthropic")

    for index, item in enumerate(providers, start=1):
        prefix = f"providers[{index}]"
        if not isinstance(item, dict):
            errors.append(f"{prefix}: entry must be a mapping")
            continue

        provider_id = item.get("id")
        label = item.get("label")
        alias = item.get("model_name")
        model = item.get("model")
        api_key_env = item.get("api_key_env")
        access = item.get("access")
        docs = item.get("docs")

        if not isinstance(provider_id, str) or not PROVIDER_ID.fullmatch(provider_id):
            errors.append(f"{prefix}: invalid provider id")
        elif provider_id in ids:
            errors.append(f"{prefix}: duplicate provider id {provider_id}")
        else:
            ids.add(provider_id)

        if not isinstance(label, str) or not label.strip():
            errors.append(f"{prefix}: missing label")
        if not isinstance(alias, str) or not MODEL_ALIAS.fullmatch(alias):
            errors.append(f"{prefix}: invalid model alias")
        elif alias in aliases:
            errors.append(f"{prefix}: duplicate model alias {alias}")
        else:
            aliases.add(alias)
        if not isinstance(model, str) or "/" not in model or SECRET_LIKE.search(model):
            errors.append(f"{prefix}: invalid or secret-like model route")
            continue
        if not isinstance(api_key_env, str) or not ENV_NAME.fullmatch(api_key_env):
            errors.append(f"{prefix}: api_key_env must be an environment-variable name")

        required_env = item.get("required_env", [])
        if not isinstance(required_env, list) or any(not isinstance(name, str) or not ENV_NAME.fullmatch(name) for name in required_env):
            errors.append(f"{prefix}: required_env must contain environment-variable names")
            required_env = []
        placeholders = set(PLACEHOLDER.findall(str(item.get("api_base", ""))))
        if not placeholders.issubset(set(required_env)):
            errors.append(f"{prefix}: api_base placeholders missing from required_env: {sorted(placeholders - set(required_env))}")

        auto_fallback = item.get("auto_fallback", False)
        if not isinstance(auto_fallback, bool):
            errors.append(f"{prefix}: auto_fallback must be a YAML boolean")
        if not isinstance(access, str) or not access.strip():
            errors.append(f"{prefix}: missing access classification")
        elif auto_fallback is True and ("paid" in access.lower() or "mixed" in access.lower()):
            errors.append(f"{prefix}: paid/mixed provider cannot enter automatic fallback")

        if not isinstance(docs, str) or urlparse(docs).scheme != "https" or not urlparse(docs).netloc:
            errors.append(f"{prefix}: documentation URL must use HTTPS")

        extra_headers = item.get("extra_headers", {})
        if not isinstance(extra_headers, dict) or any(not isinstance(k, str) or not isinstance(v, str) for k, v in extra_headers.items()):
            errors.append(f"{prefix}: extra_headers must be a string mapping")

        api_base = item.get("api_base")
        if api_base is not None:
            parsed_base = urlparse(api_base) if isinstance(api_base, str) else None
            if not parsed_base or parsed_base.scheme != "https" or not parsed_base.netloc or parsed_base.username or parsed_base.password or parsed_base.query or parsed_base.fragment:
                errors.append(f"{prefix}: custom api_base must be an HTTPS origin/path without credentials, query or fragment")

        try:
            _resolved_model, resolved_provider, _resolved_key, resolved_api_base = get_llm_provider(
                model=model,
                api_base=api_base,
            )
        except Exception as exc:  # LiteLLM's resolver can raise several provider-specific errors.
            errors.append(f"{prefix}: LiteLLM could not resolve route ({type(exc).__name__})")
            continue

        expected_provider = model.split("/", 1)[0]
        if resolved_provider != expected_provider:
            errors.append(f"{prefix}: expected adapter {expected_provider}, resolved {resolved_provider}")
        if api_base is not None and resolved_api_base != api_base:
            errors.append(f"{prefix}: custom API base was not preserved by the resolver")
        resolved.append(f"{provider_id}:{resolved_provider}")

    if errors:
        return errors
    print(f"Validated {len(providers)} provider entries with LiteLLM {version('litellm')}.")
    print("Adapter resolution: " + ", ".join(resolved))
    print("Provider order: OpenAI → Anthropic → remaining catalog entries.")
    print("No provider API requests or credential checks were performed.")
    return []


if __name__ == "__main__":
    failures = validate_catalog()
    if failures:
        for failure in failures:
            print("ERROR: " + failure, file=sys.stderr)
        raise SystemExit(1)
