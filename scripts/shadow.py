#!/usr/bin/env python3
"""Portable self-hosted Shadow multi-provider gateway bootstrap."""
from __future__ import annotations

import argparse
import errno
import getpass
import json
import os
import re
import secrets
import shlex
import shutil
import stat
import subprocess
import sys
import tempfile
from pathlib import Path
from urllib.parse import urlparse

ROOT = Path(os.path.abspath(__file__)).parents[1]
PACKAGE_ROOT = ROOT
ENV_FILE = ROOT / ".env"
LOCAL_CONFIG = ROOT / "config" / "shadow.yaml"
STARTER = ROOT / "config" / "shadow.example.yaml"
CATALOG = ROOT / "config" / "providers.catalog.yaml"
LOCAL_PROVIDERS = ROOT / "config" / "providers.local.yaml"
SHADOW_LITELLM_RUNNER = ROOT / "scripts" / "shadow_litellm.py"
SHADOW_ASGI_APP = ROOT / "scripts" / "shadow_asgi.py"
SHADOW_REQUEST_POLICY = ROOT / "scripts" / "shadow_request_policy.py"
VENV = ROOT / ".venv"
WINDOWS = os.name == "nt"


def _private_parent(path, *, create_parents=False):
    root = Path(os.path.abspath(ROOT))
    try:
        root_info = root.lstat()
    except OSError as exc:
        raise ValueError("The Shadow installation root is unavailable for private file access.") from exc
    if not stat.S_ISDIR(root_info.st_mode) or stat.S_ISLNK(root_info.st_mode):
        raise ValueError("Refusing private file access through a symbolic-link installation root.")

    target = Path(os.path.abspath(path))
    try:
        relative = target.relative_to(root)
    except ValueError as exc:
        raise ValueError("Private files must remain inside the Shadow installation.") from exc
    if not relative.parts:
        raise ValueError("A private file path is required.")

    parent = root
    for segment in relative.parts[:-1]:
        candidate = parent / segment
        try:
            info = candidate.lstat()
        except FileNotFoundError:
            if not create_parents:
                return None, relative.name
            try:
                candidate.mkdir(mode=0o700)
            except FileExistsError:
                pass
            info = candidate.lstat()
        if stat.S_ISLNK(info.st_mode) or not stat.S_ISDIR(info.st_mode):
            raise ValueError("Private files must remain inside the Shadow installation; symbolic link parents are not allowed.")
        parent = candidate
    return parent, relative.name


def read_private_text(path, *, missing_ok=False):
    parent, name = _private_parent(path)
    if parent is None:
        if missing_ok:
            return None
        raise FileNotFoundError(str(path))

    if (
        os.name != "nt"
        and os.open in os.supports_dir_fd
        and hasattr(os, "O_DIRECTORY")
        and hasattr(os, "O_NOFOLLOW")
    ):
        directory_fd = os.open(parent, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
        file_fd = None
        try:
            try:
                file_fd = os.open(name, os.O_RDONLY | os.O_NOFOLLOW, dir_fd=directory_fd)
            except FileNotFoundError:
                if missing_ok:
                    return None
                raise
            except OSError as exc:
                if exc.errno == errno.ELOOP:
                    raise ValueError("Refusing to read a private file through a symbolic link.") from exc
                raise
            info = os.fstat(file_fd)
            if not stat.S_ISREG(info.st_mode) or info.st_nlink > 1:
                raise ValueError("Private file target must be a regular file with a single link.")
            with os.fdopen(file_fd, "r", encoding="utf-8") as handle:
                file_fd = None
                return handle.read()
        finally:
            if file_fd is not None:
                os.close(file_fd)
            os.close(directory_fd)

    target = parent / name
    try:
        info = target.lstat()
    except FileNotFoundError:
        if missing_ok:
            return None
        raise
    if stat.S_ISLNK(info.st_mode) or not stat.S_ISREG(info.st_mode) or info.st_nlink > 1:
        raise ValueError("Private file target must be a regular file with a single link.")
    return target.read_text(encoding="utf-8")


def write_private_text(path, content):
    parent, name = _private_parent(path, create_parents=True)
    if parent is None:
        raise ValueError("Private file parent directory could not be created.")

    if (
        os.name != "nt"
        and os.open in os.supports_dir_fd
        and os.replace in os.supports_dir_fd
        and os.unlink in os.supports_dir_fd
        and hasattr(os, "O_DIRECTORY")
        and hasattr(os, "O_NOFOLLOW")
    ):
        directory_fd = os.open(parent, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
        temporary_name = None
        descriptor = None
        try:
            try:
                current = os.stat(name, dir_fd=directory_fd, follow_symlinks=False)
            except FileNotFoundError:
                current = None
            if current is not None:
                if stat.S_ISLNK(current.st_mode) or not stat.S_ISREG(current.st_mode):
                    raise ValueError("Refusing to overwrite a private file through a symbolic link or non-regular target.")
                if current.st_nlink > 1:
                    raise ValueError("Refusing to overwrite a private file with multiple hard links.")

            flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW
            for _ in range(8):
                candidate = "." + name + "." + secrets.token_hex(8) + ".tmp"
                try:
                    descriptor = os.open(candidate, flags, 0o600, dir_fd=directory_fd)
                    temporary_name = candidate
                    break
                except FileExistsError:
                    continue
            else:
                raise FileExistsError("Unable to allocate a private temporary file.")

            with os.fdopen(descriptor, "w", encoding="utf-8", newline="\n") as handle:
                descriptor = None
                handle.write(content)
                handle.flush()
                os.fsync(handle.fileno())
            os.replace(temporary_name, name, src_dir_fd=directory_fd, dst_dir_fd=directory_fd)
            temporary_name = None
            try:
                os.fsync(directory_fd)
            except OSError:
                pass
        finally:
            if descriptor is not None:
                os.close(descriptor)
            if temporary_name is not None:
                try:
                    os.unlink(temporary_name, dir_fd=directory_fd)
                except FileNotFoundError:
                    pass
            os.close(directory_fd)
        return

    target = parent / name
    try:
        current = target.lstat()
    except FileNotFoundError:
        current = None
    if current is not None:
        if stat.S_ISLNK(current.st_mode) or not stat.S_ISREG(current.st_mode):
            raise ValueError("Refusing to overwrite a private file through a symbolic link or non-regular target.")
        if current.st_nlink > 1:
            raise ValueError("Refusing to overwrite a private file with multiple hard links.")

    descriptor, temporary_name = tempfile.mkstemp(prefix="." + name + ".", suffix=".tmp", dir=str(parent))
    try:
        with os.fdopen(descriptor, "w", encoding="utf-8", newline="\n") as handle:
            handle.write(content)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(temporary_name, target)
    finally:
        try:
            os.unlink(temporary_name)
        except FileNotFoundError:
            pass


def protect_existing_private_file(path):
    if os.name == "nt":
        read_private_text(path, missing_ok=False)
        return

    parent, name = _private_parent(path)
    if parent is None:
        raise FileNotFoundError(str(path))
    directory_fd = os.open(parent, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    file_fd = None
    try:
        file_fd = os.open(name, os.O_RDONLY | os.O_NOFOLLOW, dir_fd=directory_fd)
        info = os.fstat(file_fd)
        if not stat.S_ISREG(info.st_mode) or info.st_nlink > 1:
            raise ValueError("Private file must be a regular file with a single link.")
        os.fchmod(file_fd, 0o600)
    except OSError as exc:
        raise ValueError("Unable to securely open the existing private file.") from exc
    finally:
        if file_fd is not None:
            os.close(file_fd)
        os.close(directory_fd)


def read_env():
    content = read_private_text(ENV_FILE, missing_ok=True)
    values = {}
    if content is None:
        return values
    for raw in content.splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        if line.startswith("export "):
            line = line[7:].lstrip()
        k, v = line.split("=", 1)
        raw_value = v.strip()
        if raw_value and raw_value[0] in {"'", '"'}:
            try:
                parsed = shlex.split(raw_value, comments=False, posix=True)
                raw_value = parsed[0] if len(parsed) == 1 else raw_value
            except ValueError:
                pass
        values[k.strip()] = raw_value
    return values


def write_env(values):
    content = (
        "# Private local credentials. Never commit this file.\n"
        "# Add optional provider keys below.\n\n"
        + "\n".join(f"{k}={shlex.quote(str(v))}" for k, v in values.items())
        + "\n"
    )
    write_private_text(ENV_FILE, content)


def private_path_exists(path, *, kind="file"):
    parent, name = _private_parent(path)
    if parent is None:
        return False
    target = parent / name
    try:
        info = target.lstat()
    except FileNotFoundError:
        return False
    if stat.S_ISLNK(info.st_mode):
        raise ValueError("Refusing to use a managed path through a symbolic link.")
    if kind == "directory":
        if not stat.S_ISDIR(info.st_mode):
            raise ValueError("Managed environment path is not a regular directory.")
    else:
        if not stat.S_ISREG(info.st_mode):
            raise ValueError("Managed executable path is not a regular file.")
        if info.st_nlink > 1:
            raise ValueError("Managed executable must not have external hard links.")
    return True


def pybin():
    return VENV / ("Scripts/python.exe" if WINDOWS else "bin/python")


def litellm_bin():
    return VENV / ("Scripts/litellm.exe" if WINDOWS else "bin/litellm")



def read_packaged_text(path):
    target = Path(os.path.abspath(path))
    root = Path(os.path.abspath(PACKAGE_ROOT))
    try:
        relative = target.relative_to(root)
    except ValueError as exc:
        raise ValueError("Packaged metadata must remain inside the installed package.") from exc
    parent = root
    root_info = root.lstat()
    if not stat.S_ISDIR(root_info.st_mode) or stat.S_ISLNK(root_info.st_mode):
        raise ValueError("Packaged metadata root is not a regular directory.")
    for segment in relative.parts[:-1]:
        parent = parent / segment
        info = parent.lstat()
        if stat.S_ISLNK(info.st_mode) or not stat.S_ISDIR(info.st_mode):
            raise ValueError("Packaged metadata contains a symbolic-link parent.")
    file_path = parent / relative.name
    info = file_path.lstat()
    if stat.S_ISLNK(info.st_mode) or not stat.S_ISREG(info.st_mode):
        raise ValueError("Packaged metadata must be a regular file.")
    if os.name != "nt" and hasattr(os, "O_NOFOLLOW"):
        descriptor = os.open(file_path, os.O_RDONLY | os.O_NOFOLLOW)
        try:
            if not stat.S_ISREG(os.fstat(descriptor).st_mode):
                raise ValueError("Packaged metadata must be a regular file.")
            with os.fdopen(descriptor, "r", encoding="utf-8") as handle:
                descriptor = None
                return handle.read()
        finally:
            if descriptor is not None:
                os.close(descriptor)
    return file_path.read_text(encoding="utf-8")

def load_yaml(path, default):
    import yaml
    path = Path(path)
    if path in {CATALOG, STARTER}:
        content = read_packaged_text(path)
    else:
        content = read_private_text(path, missing_ok=True)
    if content is None:
        return default
    return yaml.safe_load(content) or default


def save_yaml_private(path, data):
    import yaml
    write_private_text(path, yaml.safe_dump(data, sort_keys=False, allow_unicode=True))


def local_provider_models(values):
    data = load_yaml(LOCAL_PROVIDERS, {"providers": []})
    result = []
    for provider in data.get("providers", []):
        key_env = provider["api_key_env"]
        if not values.get(key_env):
            continue
        protocol = provider["protocol"]
        prefix = "openai/" if protocol == "openai" else "anthropic/"
        params = {
            "model": prefix + provider["model"],
            "api_key": "os.environ/" + key_env,
            "api_base": provider["api_base"],
            "timeout": 120,
        }
        result.append({
            "model_name": provider["model_name"],
            "litellm_params": params,
        })
    return result


def enabled_models(values):
    data = load_yaml(CATALOG, {"providers": []})
    result = []
    for provider in data.get("providers", []):
        required = [provider["api_key_env"], *provider.get("required_env", [])]
        if not all(values.get(key) for key in required):
            continue
        params = {
            "model": provider["model"],
            "api_key": "os.environ/" + provider["api_key_env"],
            "timeout": 120,
        }
        if provider.get("api_base"):
            base = provider["api_base"]
            for key in provider.get("required_env", []):
                base = base.replace("$" + "{" + key + "}", values[key])
            params["api_base"] = base
        if provider.get("extra_headers"):
            params["extra_headers"] = provider["extra_headers"]
        result.append({
            "model_name": provider["model_name"],
            "litellm_params": params,
        })
    result.extend(local_provider_models(values))
    for key_env, base_env, model_env, alias, prefix in [
        ("CUSTOM_OPENAI_API_KEY", "CUSTOM_OPENAI_BASE_URL", "CUSTOM_OPENAI_MODEL", "shadow-custom-openai", "openai/"),
        ("CUSTOM_ANTHROPIC_API_KEY", "CUSTOM_ANTHROPIC_BASE_URL", "CUSTOM_ANTHROPIC_MODEL", "shadow-custom-anthropic", "anthropic/"),
    ]:
        if values.get(key_env) and values.get(base_env) and values.get(model_env):
            result.append({
                "model_name": alias,
                "litellm_params": {
                    "model": prefix + values[model_env],
                    "api_base": values[base_env],
                    "api_key": "os.environ/" + key_env,
                    "timeout": 120,
                },
            })
    return result


def catalog_provider_allows_fallback(provider):
    access = str(provider.get("access", "unknown")).lower()
    return bool(provider.get("auto_fallback", False)) and "paid" not in access and "mixed" not in access


def custom_provider_allows_fallback(provider):
    access = str(provider.get("access", "unknown")).lower()
    return bool(provider.get("auto_fallback", False)) and (
        access == "free" or provider.get("allow_charges", False) is True
    )


def protect_existing_yaml_private(path):
    protect_existing_private_file(path)


def build_config(values):
    import yaml
    cfg = yaml.safe_load(STARTER.read_text(encoding="utf-8"))
    litellm_settings = cfg.setdefault("litellm_settings", {})
    if not isinstance(litellm_settings, dict):
        raise ValueError("The Shadow starter config must define litellm_settings as a YAML map.")
    litellm_settings["public_skills_index"] = False
    general_settings = cfg.setdefault("general_settings", {})
    if not isinstance(general_settings, dict):
        raise ValueError("The Shadow starter config must define general_settings as a YAML map.")
    # The supported Shadow deployment uses one master key and no DB-backed user
    # password lifecycle. Do not allow LiteLLM's optional HIBP request to create
    # an unexpected outbound request when that unsupported route is reached.
    general_settings["password_policy_check_breached_passwords"] = False
    local_model = values.get("SHADOW_OLLAMA_MODEL")
    if local_model:
        if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._:-]*", local_model):
            raise ValueError("SHADOW_OLLAMA_MODEL must be a valid local Ollama model identifier.")
        for item in cfg.get("model_list", []):
            if item.get("model_name") in {"shadow-local", "shadow-auto"}:
                params = item.setdefault("litellm_params", {})
                if str(params.get("model", "")).startswith(("ollama/", "ollama_chat/")):
                    params["model"] = "ollama_chat/" + local_model
                    params["think"] = False
    providers = enabled_models(values)
    cfg["model_list"].extend(providers)
    catalog = load_yaml(CATALOG, {"providers": []})
    local = load_yaml(LOCAL_PROVIDERS, {"providers": []})
    safe_ids = {
        provider["model_name"]
        for provider in catalog.get("providers", [])
        if catalog_provider_allows_fallback(provider)
    }
    safe_ids.update(
        provider["model_name"]
        for provider in local.get("providers", [])
        if custom_provider_allows_fallback(provider)
    )
    automatic = [provider for provider in providers if provider["model_name"] in safe_ids]
    if automatic:
        cfg["model_list"][1] = {
            "model_name": "shadow-auto",
            "litellm_params": dict(automatic[0]["litellm_params"]),
        }
        cfg["router_settings"] = {
            "fallbacks": [{
                "shadow-auto": [provider["model_name"] for provider in automatic[1:]] + ["shadow-local"]
            }]
        }
    else:
        cfg["router_settings"] = {"fallbacks": [{"shadow-auto": ["shadow-local"]}]}
    return cfg


def add_provider(_):
    print("\nAdicionar endpoint próprio ao Shadow")
    print("Compatibilidade: OpenAI Chat Completions ou Anthropic Messages.")
    provider_id = input("Identificador curto (ex.: minha-api): ").strip().lower()
    if not re.fullmatch(r"[a-z0-9][a-z0-9_-]{1,39}", provider_id) or provider_id in {"openai", "anthropic"}:
        print("Identificador inválido ou reservado. Use 2-40 caracteres: letras, números, hífen ou underscore.")
        return 2

    data = load_yaml(LOCAL_PROVIDERS, {"providers": []})
    if any(item.get("id") == provider_id for item in data.get("providers", [])):
        print("Já existe um endpoint com esse identificador.")
        return 2

    label = input("Nome para exibição: ").strip()
    if not label:
        print("O nome é obrigatório.")
        return 2
    protocol = input("Protocolo [1=OpenAI-compatible, 2=Anthropic Messages] (1): ").strip() or "1"
    protocol = {"1": "openai", "2": "anthropic"}.get(protocol)
    if not protocol:
        print("Opção de protocolo inválida.")
        return 2
    if protocol == "openai":
        print("Dica: muitos provedores OpenAI-compatible usam uma Base URL terminada em /v1.")
    else:
        print("Dica: use a raiz da API Anthropic-compatible; não acrescente /v1/messages.")

    api_base = input("Base URL do provedor: ").strip().rstrip("/")
    parsed = urlparse(api_base)
    if parsed.scheme not in {"http", "https"} or not parsed.netloc or parsed.username or parsed.password or parsed.fragment:
        print("URL inválida. Use http(s), sem credenciais embutidas nem fragmento.")
        return 2
    model = input("ID exato do modelo no provedor: ").strip()
    if not model or any(char.isspace() for char in model):
        print("ID do modelo inválido.")
        return 2

    access = input("Acesso [free/paid/mixed/unknown] (unknown): ").strip().lower() or "unknown"
    if access not in {"free", "paid", "mixed", "unknown"}:
        print("Classificação inválida.")
        return 2

    auto_fallback = False
    allow_charges = False
    if access == "free":
        auto_fallback = input("Permitir uso no fallback automático? [s/N]: ").strip().lower() in {"s", "sim", "y", "yes"}
    elif access in {"paid", "mixed"}:
        print("ATENÇÃO: o fallback automático pode consumir créditos e gerar cobranças sem seleção manual do alias.")
        allow_charges = input("Para autorizar esse comportamento, digite SIM: ").strip() == "SIM"
        auto_fallback = allow_charges

    key_env = "SHADOW_CUSTOM_" + re.sub(r"[^A-Z0-9]+", "_", provider_id.upper()).strip("_") + "_API_KEY"
    values = read_env()
    if key_env in values:
        print(f"A variável {key_env} já existe. Escolha outro identificador.")
        return 2
    api_key = getpass.getpass("Chave de API (não será exibida): ").strip()
    if not api_key or any(ord(char) in {0, 10, 13} for char in api_key):
        print("A chave não pode ficar vazia nem conter quebras de linha ou caracteres nulos.")
        return 2
    values[key_env] = api_key
    write_env(values)

    data.setdefault("providers", []).append({
        "id": provider_id,
        "label": label,
        "protocol": protocol,
        "model_name": "shadow-custom-" + provider_id,
        "model": model,
        "api_base": api_base,
        "api_key_env": key_env,
        "access": access,
        "auto_fallback": auto_fallback,
        "allow_charges": allow_charges,
    })
    save_yaml_private(LOCAL_PROVIDERS, data)
    print("\nEndpoint cadastrado. A chave ficou somente no .env privado.")
    print(f"Alias local: shadow-custom-{provider_id}")
    print("Agora execute: python scripts/shadow.py refresh")
    print("Depois reinicie o Shadow. O alias aparecerá em /v1/models.")
    print("Fallback automático habilitado." if auto_fallback else "O endpoint permanece manual e não entra no fallback automático.")
    return 0


def setup(_):
    if read_private_text(ENV_FILE, missing_ok=True) is None:
        template = read_private_text(ROOT / ".env.example", missing_ok=True) or ""
        write_private_text(ENV_FILE, template)
    values = read_env()
    if not values.get("LITELLM_MASTER_KEY"):
        values["LITELLM_MASTER_KEY"] = "sk-shadow-" + secrets.token_urlsafe(36)
        write_env(values)
    else:
        protect_existing_private_file(ENV_FILE)
    ensure_venv()
    setup_script = ROOT / "scripts" / "shadow.py"
    if not private_path_exists(pybin()) or not private_path_exists(setup_script):
        raise ValueError("Managed Python or setup entry point is missing or unsafe.")
    subprocess.run(
        [str(pybin()), str(setup_script), "_finish_setup"],
        cwd=ROOT,
        check=True,
    )
    return 0


def ensure_venv():
    private_path_exists(VENV, kind="directory")
    uv = shutil.which("uv")
    if not private_path_exists(pybin()):
        if uv:
            subprocess.run([uv, "venv", str(VENV), "--python", sys.executable], check=True)
        else:
            subprocess.run([sys.executable, "-m", "venv", str(VENV)], check=True)
    requirements = ROOT / ("requirements.lock" if (ROOT / "requirements.lock").exists() else "requirements.txt")
    if uv:
        subprocess.run([uv, "pip", "install", "--require-hashes", "--only-binary=:all:", "--python", str(pybin()), "-r", str(requirements)], check=True)
        # Additive installs keep obsolete wheels; remove the retired dependency without touching optional audio.
        subprocess.run([uv, "pip", "uninstall", "--python", str(pybin()), "orjson"], check=True)
    else:
        # Restore pip only from the wheel bundled with this Python installation.
        # Do not fetch an unpinned pip upgrade from the network in the fallback path.
        subprocess.run([str(pybin()), "-m", "ensurepip", "--upgrade"], check=True)
        subprocess.run([str(pybin()), "-m", "pip", "install", "--require-hashes", "--only-binary=:all:", "-r", str(requirements)], check=True)
        subprocess.run([str(pybin()), "-m", "pip", "uninstall", "--yes", "orjson"], check=True)


def save_provider_credentials(payload):
    if not isinstance(payload, dict) or not payload:
        raise ValueError("No provider credentials supplied.")
    catalog = load_yaml(CATALOG, {"providers": []})
    allowed = set()
    for provider in catalog.get("providers", []):
        allowed.add(provider["api_key_env"])
        allowed.update(provider.get("required_env", []))
    allowed.add("SHADOW_OLLAMA_MODEL")
    for key in payload:
        if not isinstance(key, str) or not re.fullmatch(r"[A-Z][A-Z0-9_]{1,100}", key):
            raise ValueError("Invalid environment variable name.")
        if key not in allowed and not (key.startswith("SHADOW_CUSTOM_") and key.endswith("_API_KEY")):
            raise ValueError(f"Credential variable is not part of the provider catalog: {key}")
        if key == "LITELLM_MASTER_KEY":
            raise ValueError("The local master key cannot be overwritten by provider setup.")
        if key == "SHADOW_OLLAMA_MODEL" and (not isinstance(payload[key], str) or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._:-]*", payload[key])):
            raise ValueError("Invalid local Ollama model identifier.")
    if any(not isinstance(value, str) or not value or any(ord(char) in {0, 10, 13} for char in value) for value in payload.values()):
        raise ValueError("Credential values must be non-empty single-line strings.")
    values = read_env()
    values.update(payload)
    write_env(values)
    print(f"Saved {len(payload)} private provider setting(s) to the .env file.")
    return 0


def finish_setup(_):
    values = read_env()
    existing_config = read_private_text(LOCAL_CONFIG, missing_ok=True)
    if existing_config is not None:
        protect_existing_yaml_private(LOCAL_CONFIG)
        print("Configuração local existente preservada. Execute refresh para regenerá-la explicitamente a partir do .env e dos provedores locais.")
    else:
        cfg = build_config(values)
        save_yaml_private(LOCAL_CONFIG, cfg)
        print("Setup concluído. Config local criada e chave mestra gerada.")
    print(f"Provedores remotos ativados: {len(enabled_models(values))}; nenhum é obrigatório.")
    print("Para custo zero: instale Ollama, execute: ollama pull llama3.2:3b")
    print("Depois: python scripts/shadow.py start")
    return 0


def configure(_):
    values = read_env()
    data = load_yaml(CATALOG, {"providers": []})
    print("Provedores do catálogo. Cadastre as variáveis no .env para ativá-los:")
    for provider in data.get("providers", []):
        required = [provider["api_key_env"], *provider.get("required_env", [])]
        state = "ATIVO" if all(values.get(key) for key in required) else "opcional"
        auto = "auto-fallback" if catalog_provider_allows_fallback(provider) else "manual-only by default"
        print(f"[{state}] {provider['label']} | {', '.join(required)} | {provider['access']} | {auto} | {provider['docs']}")
    local = load_yaml(LOCAL_PROVIDERS, {"providers": []})
    for provider in local.get("providers", []):
        state = "ATIVO" if values.get(provider["api_key_env"]) else "sem chave"
        auto = "auto-fallback" if custom_provider_allows_fallback(provider) else "manual-only"
        print(f"[{state}] {provider['label']} | {provider['protocol']} | {provider['access']} | alias={provider['model_name']} | {auto}")
    print("\nPara cadastrar uma API própria: python scripts/shadow.py add-provider")
    return 0


def refresh(_):
    values = read_env()
    if not values.get("LITELLM_MASTER_KEY"):
        print("Execute setup primeiro.")
        return 2
    cfg = build_config(values)
    save_yaml_private(LOCAL_CONFIG, cfg)
    print(f"Config atualizada: {len(cfg['model_list'])} aliases; {len(enabled_models(values))} provedores remotos ativos.")
    return 0


def unsupported_authorization_config(config, environment):
    """Return a safe explanation when unsupported authorization is configured.

    LiteLLM's pinned router-core access-group filter currently returns the original
    deployment list when a scoped key's allowed groups have an empty intersection
    with a model's configured groups. A custom_auth callback also replaces the
    normal user_api_key_auth path. Shadow therefore supports only its built-in,
    single-user master-key authentication until dedicated authorization E2E coverage
    and a reviewed shared-authentication design exist.
    """
    general_settings = config.get("general_settings", {}) if isinstance(config, dict) else {}
    if not isinstance(general_settings, dict):
        general_settings = {}

    database_configured = bool(
        general_settings.get("database_url")
        or general_settings.get("DATABASE_URL")
        or (environment or {}).get("DATABASE_URL")
    )
    custom_auth_configured = general_settings.get("custom_auth") is not None
    access_groups_configured = False
    model_list = config.get("model_list", []) if isinstance(config, dict) else []
    if isinstance(model_list, list):
        for deployment in model_list:
            if not isinstance(deployment, dict):
                continue
            model_info = deployment.get("model_info", {})
            if isinstance(model_info, dict) and model_info.get("access_groups"):
                access_groups_configured = True
                break

    if database_configured or access_groups_configured or custom_auth_configured:
        return (
            "O Shadow suporta somente a autenticação local padrão por chave mestra. "
            "Não configure DATABASE_URL/database_url, model_info.access_groups não "
            "vazio nem general_settings.custom_auth. O filtro de grupos da versão "
            "fixada do LiteLLM não falha fechado quando nenhum grupo configurado "
            "corresponde, e custom_auth substitui o fluxo padrão user_api_key_auth, "
            "podendo ignorar as verificações normais de autenticação. Essas opções "
            "permanecem bloqueadas até uma correção upstream ser verificada e o "
            "Shadow incluir testes específicos de autorização. Remova a URL do "
            "banco, as entradas access_groups e o callback custom_auth; mantenha "
            "o gateway no modo local com chave mestra."
        )
    return None


def unsupported_external_integrations(config, environment):
    """Reject LiteLLM extension points that execute plugins or export request data.

    Shadow's supported Gateway is a local, single-user OpenAI/Anthropic-compatible
    proxy. Its generated config has no third-party callbacks, alerting sinks or
    provider-specific upload handlers. Those extension points can import arbitrary
    Python modules or transmit prompts/responses to external services.
    """
    if not isinstance(config, dict):
        return "Configuração inválida: o arquivo LiteLLM deve conter um mapa YAML no nível principal."

    litellm_settings = config.get("litellm_settings", {})
    if not isinstance(litellm_settings, dict):
        return "O Shadow exige litellm_settings como um mapa YAML."

    public_skills_index = litellm_settings.get("public_skills_index")
    if public_skills_index is not None and public_skills_index is not False:
        return (
            "O Shadow mantém desativado o índice público de Agent Skills do LiteLLM, "
            "pois ele expõe arquivos de skills sem autenticação. "
            "Mantenha litellm_settings.public_skills_index=false."
        )
    # Normalize older configs so an omitted key cannot change behavior across LiteLLM upgrades.
    litellm_settings["public_skills_index"] = False

    unsupported_top_level = {
        "mcp_servers": "servidores MCP que podem abrir processos stdio ou conexões externas",
        "mcp_tools": "ferramentas MCP externas",
        "agents": "orquestração de agentes",
        "agent_list": "orquestração de agentes",
        "vector_store_registry": "integrações externas de vector stores",
        "worker_registry": "registro de workers externos",
        "policies": "políticas dinâmicas do proxy",
        "policy_attachments": "anexos dinâmicos de políticas",
    }
    for key, description in unsupported_top_level.items():
        if config.get(key) not in (None, "", [], {}):
            return (
                f"O Shadow Gateway não permite {description} na configuração LiteLLM ({key}). "
                "O MCP Hub é um processo separado e usa a sua própria configuração."
            )

    # LiteLLM 1.111.0 reads guardrails from the top-level config (not only
    # litellm_settings) and initializes custom guardrail callbacks from it.
    # This is a code-execution extension point and is outside Shadow's contract.
    top_level_guardrails = config.get("guardrails")
    if top_level_guardrails not in (None, "", [], {}):
        return (
            "O Shadow não permite guardrails no nível principal do LiteLLM. "
            "Essa seção pode inicializar callbacks e código Python customizado; "
            "remova a chave guardrails do YAML."
        )

    blocked_settings = (
        "callbacks",
        "success_callback",
        "failure_callback",
        "audit_log_callbacks",
        "post_call_rules",
        "guardrails",
        "custom_provider_map",
        "mcp_aliases",
        "public_mcp_servers",
    )
    for key in blocked_settings:
        value = litellm_settings.get(key)
        if value not in (None, "", [], {}):
            return (
                "O Shadow não habilita callbacks, guardrails ou plugins externos do LiteLLM. "
                "Esses pontos podem executar módulos de terceiros ou transmitir prompts e respostas. "
                "Remova a configuração de integração externa e mantenha o logger local padrão."
            )

    general_settings = config.get("general_settings", {})
    if not isinstance(general_settings, dict):
        return "O Shadow exige general_settings como um mapa YAML."
    breach_check = general_settings.get("password_policy_check_breached_passwords", False)
    if breach_check is not False:
        return (
            "O Shadow desativa a consulta externa HIBP de senhas comprometidas. "
            "O Gateway usa autenticação por master key e não oferece gestão de senhas "
            "de usuários via banco; mantenha general_settings.password_policy_check_breached_passwords=false."
        )
    # Normalize legacy configs that predate this explicit privacy default.
    general_settings["password_policy_check_breached_passwords"] = False
    if general_settings.get("alerting") not in (None, "", [], {}):
        return (
            "O Shadow não habilita destinos externos de alerting do LiteLLM. "
            "Remova general_settings.alerting para manter os dados de requisição no Gateway local."
        )

    if config.get("custom_provider_map") not in (None, "", [], {}):
        return "O Shadow não permite custom_provider_map ou carregadores de provedores Python arbitrários."

    configured_environment = config.get("environment_variables", {})
    if not isinstance(configured_environment, dict):
        return "O Shadow exige environment_variables como um mapa YAML quando essa seção é usada."
    if any(not isinstance(key, str) for key in configured_environment):
        return "As chaves de environment_variables devem ser nomes de variáveis em texto."
    normalized_environment = {}
    for key, value in configured_environment.items():
        normalized_environment.setdefault(key.upper(), []).append(value)
    if "BOTOCORE_EXPERIMENTAL__PLUGINS" in normalized_environment:
        return (
            "O Shadow bloqueia BOTOCORE_EXPERIMENTAL__PLUGINS também dentro do YAML. "
            "Essa variável pode carregar plugins Python externos no Botocore."
        )
    xet_overrides = normalized_environment.get("HF_HUB_DISABLE_XET", [])
    allowed_xet_values = {"1", "true", "yes", "on"}
    if any(str(value).strip().lower() not in allowed_xet_values for value in xet_overrides):
        return (
            "O Shadow mantém HF_HUB_DISABLE_XET ativo e não aceita reativar o transporte Xet "
            "por environment_variables no YAML."
        )
    if "LITELLM_UI_PATH" in normalized_environment:
        return "O Shadow controla LITELLM_UI_PATH para manter os arquivos do painel LiteLLM desabilitados."

    model_list = config.get("model_list", [])
    if not isinstance(model_list, list):
        return "O Shadow exige model_list como uma lista YAML."
    for deployment in model_list:
        if not isinstance(deployment, dict):
            return "Cada deployment de model_list deve ser um mapa YAML."
        params = deployment.get("litellm_params", {})
        if not isinstance(params, dict):
            return "O Shadow exige litellm_params como um mapa em cada deployment."
        provider = str(params.get("custom_llm_provider", "")).lower()
        model = str(params.get("model", "")).lower()
        if provider == "gigachat" or model.startswith(("gigachat/", "gigachat_chat/")):
            return (
                "O provedor GigaChat não faz parte do catálogo suportado pelo Shadow. "
                "A integração de arquivos do LiteLLM desabilita a verificação TLS ao baixar imagens por URL. "
                "Remova esse deployment e use um provedor publicado no catálogo."
            )
    return None


def ensure_litellm_ui_disabled(environment):
    """Point LiteLLM's optional admin UI mounts at a private, empty static tree.

    LiteLLM 1.111.0 mounts its bundled admin UI at /ui and its JavaScript assets
    at /_next. Shadow exposes its own status UI separately and does not need the
    LiteLLM dashboard. An empty _next directory keeps the API operational while
    ensuring the bundled dashboard assets cannot be served by this Gateway.
    """
    ui_dir = ROOT / ".runtime" / "litellm-ui-disabled"
    _private_parent(ui_dir / "index.html", create_parents=True)
    ui_info = ui_dir.lstat()
    if stat.S_ISLNK(ui_info.st_mode) or not stat.S_ISDIR(ui_info.st_mode):
        raise ValueError("Refusing an unsafe LiteLLM UI runtime directory.")
    if os.name != "nt":
        os.chmod(ui_dir, 0o700)

    next_dir = ui_dir / "_next"
    _private_parent(next_dir / ".shadow-private-marker", create_parents=True)
    next_info = next_dir.lstat()
    if stat.S_ISLNK(next_info.st_mode) or not stat.S_ISDIR(next_info.st_mode):
        raise ValueError("Refusing an unsafe LiteLLM static asset directory.")
    if os.name != "nt":
        os.chmod(next_dir, 0o700)

    allowed_entries = {"index.html", ".litellm_ui_ready", "_next"}
    unexpected = {entry.name for entry in ui_dir.iterdir()} - allowed_entries
    if unexpected or any(next_dir.iterdir()):
        raise ValueError("The disabled LiteLLM UI directory must remain empty except for its static placeholder.")

    write_private_text(
        ui_dir / "index.html",
        "<!doctype html>\n<html lang=\"en\"><head><meta charset=\"utf-8\"><meta name=\"viewport\" content=\"width=device-width,initial-scale=1\"><title>Shadow Gateway</title></head><body><main><h1>LiteLLM admin UI disabled</h1><p>The Shadow Gateway serves its API only. Use the separate Shadow status interface.</p></main></body></html>\n",
    )
    write_private_text(ui_dir / ".litellm_ui_ready", "Shadow-managed empty UI asset tree.\n")
    environment["LITELLM_UI_PATH"] = str(ui_dir)
    environment.pop("BOTOCORE_EXPERIMENTAL__PLUGINS", None)
    # LiteLLM may download a tokenizer through huggingface_hub for some manually
    # configured models. Disable the optional Xet native transport so untrusted
    # remote chunk headers stay on the bounded, standard HTTP download path.
    environment["HF_HUB_DISABLE_XET"] = "1"


def validate(_):
    if read_private_text(LOCAL_CONFIG, missing_ok=True) is None:
        print("Execute setup primeiro.")
        return 2
    cfg = load_yaml(LOCAL_CONFIG, {})
    environment = os.environ.copy()
    environment.update(read_env())
    unsupported = unsupported_authorization_config(cfg, environment) or unsupported_external_integrations(cfg, environment)
    if unsupported:
        print("Configuração não suportada: " + unsupported)
        return 2
    names = [item["model_name"] for item in cfg.get("model_list", [])]
    if len(names) != len(set(names)) or not {"shadow-local", "shadow-auto"}.issubset(names):
        print("Config inválida.")
        return 2
    print(f"OK: {len(names)} aliases; local e auto presentes.")
    return 0


def start(args):
    if read_private_text(LOCAL_CONFIG, missing_ok=True) is None:
        print("Execute setup primeiro.")
        return 2
    cfg = load_yaml(LOCAL_CONFIG, {})
    values = read_env()
    env = os.environ.copy()
    env.update(values)
    unsupported = unsupported_authorization_config(cfg, env) or unsupported_external_integrations(cfg, env)
    if unsupported:
        print("Configuração não suportada: " + unsupported)
        return 2
    if not private_path_exists(litellm_bin()):
        raise ValueError("LiteLLM executable is missing or uses an unsafe managed path.")
    for runtime_module in (SHADOW_LITELLM_RUNNER, SHADOW_ASGI_APP, SHADOW_REQUEST_POLICY):
        if not private_path_exists(runtime_module):
            raise ValueError("Shadow's ASGI security runtime is missing or uses an unsafe managed path.")
    if not values.get("LITELLM_MASTER_KEY"):
        print("Chave local ausente. Execute setup.")
        return 2
    ensure_litellm_ui_disabled(env)
    cmd = [str(pybin()), str(SHADOW_LITELLM_RUNNER), "--config", str(LOCAL_CONFIG), "--host", "127.0.0.1", "--port", str(args.port)]
    print(f"Shadow API em http://127.0.0.1:{args.port}; Ctrl+C encerra.")
    return subprocess.call(cmd, cwd=ROOT, env=env)


def ollama_status():
    binary = shutil.which("ollama")
    if not binary:
        return False, "Ollama não encontrado no PATH."
    try:
        result = subprocess.run([binary, "list"], capture_output=True, text=True, timeout=8, check=False)
    except (OSError, subprocess.TimeoutExpired):
        return False, "Não foi possível consultar Ollama."
    if result.returncode != 0:
        return False, "Ollama não respondeu. Inicie o serviço e tente novamente."
    rows = [line.strip() for line in result.stdout.splitlines()[1:] if line.strip()]
    if not rows:
        return True, "Ollama está disponível, mas ainda não há modelos baixados."
    return True, "Modelos locais: " + ", ".join(row.split()[0] for row in rows[:8])


def configure_catalog_interactively():
    catalog = load_yaml(CATALOG, {"providers": []})
    providers = catalog.get("providers", [])
    if not providers:
        print("O catálogo de provedores está vazio.")
        return 2
    print("\nProvedores catalogados (a disponibilidade depende da sua conta):")
    for index, provider in enumerate(providers, start=1):
        required = [provider["api_key_env"], *provider.get("required_env", [])]
        print(f"  {index}. {provider['label']} — {provider['access']} — alias {provider['model_name']}")
        print(f"     Credenciais: {', '.join(required)}")
        print(f"     Documentação: {provider['docs']}")
    choice = input("\nNúmero do provedor para configurar (0 cancela): ").strip()
    if choice == "0":
        return 0
    if not choice.isdigit() or not 1 <= int(choice) <= len(providers):
        print("Seleção inválida.")
        return 2
    provider = providers[int(choice) - 1]
    values = read_env()
    required = [provider["api_key_env"], *provider.get("required_env", [])]
    pending = {}
    for key in required:
        if values.get(key):
            replace = input(f"{key} já está preenchida. Substituir? [s/N]: ").strip().lower() in {"s", "sim", "y", "yes"}
            if not replace:
                continue
        if key.endswith("_ID"):
            value = input(f"{key}: ").strip()
        else:
            value = getpass.getpass(f"{key} (entrada oculta): ").strip()
        if value and any(ord(char) in {0, 10, 13} for char in value):
            print(f"Valor inválido para {key}: não use quebras de linha ou caracteres nulos.")
            return 2
        if value:
            pending[key] = value
    values.update(pending)
    missing = [key for key in required if not values.get(key)]
    if missing:
        print("Configuração não salva. Faltam: " + ", ".join(missing))
        return 2
    write_env(values)
    print(f"\nCredenciais locais salvas para {provider['label']}. Os valores não foram exibidos.")
    print(f"Alias: {provider['model_name']}")
    print("Fallback automático: " + ("habilitado pelo catálogo" if catalog_provider_allows_fallback(provider) else "desabilitado; seleção manual"))
    return refresh(None)


def print_client_quickstart():
    print("\nConexão do cliente")
    print("OpenAI-compatible Base URL: http://127.0.0.1:4000/v1")
    print("Anthropic Messages Base URL: http://127.0.0.1:4000")
    print("API key: LITELLM_MASTER_KEY do .env privado desta instalação")
    print("Modelo: use o alias exato exibido por /v1/models (ex.: shadow-local ou shadow-auto).")
    print("\nConsulte os exemplos completos:")
    print("  docs/pt-BR/integracao-clientes.md")
    print("  docs/client-integrations.md")
    print("Não copie chaves upstream para OpenCode, Cline, Continue, Kilo, Aider ou Claude Code.")


def onboard(_):
    if not private_path_exists(pybin()):
        print("Preparando ambiente isolado do Shadow...")
        if read_private_text(ENV_FILE, missing_ok=True) is None:
            template = read_private_text(ROOT / ".env.example", missing_ok=True) or ""
            write_private_text(ENV_FILE, template)
        values = read_env()
        if not values.get("LITELLM_MASTER_KEY"):
            values["LITELLM_MASTER_KEY"] = "sk-shadow-" + secrets.token_urlsafe(36)
            write_env(values)
        else:
            protect_existing_private_file(ENV_FILE)
        ensure_venv()
        setup_script = ROOT / "scripts" / "shadow.py"
        if not private_path_exists(pybin()) or not private_path_exists(setup_script):
            raise ValueError("Managed Python or setup entry point is missing or unsafe.")
        setup_result = subprocess.call([str(pybin()), str(setup_script), "_finish_setup"], cwd=ROOT)
        if setup_result != 0:
            return setup_result
        return subprocess.call([str(pybin()), str(setup_script), "onboard"], cwd=ROOT)

    if read_private_text(ENV_FILE, missing_ok=True) is None or read_private_text(LOCAL_CONFIG, missing_ok=True) is None or not read_env().get("LITELLM_MASTER_KEY"):
        answer = input("Esta instalação ainda não foi preparada. Executar setup agora? [S/n]: ").strip().lower()
        if answer in {"n", "não", "nao", "no"}:
            print("Execute python scripts/shadow.py setup quando quiser iniciar.")
            return 0
        setup_script = ROOT / "scripts" / "shadow.py"
        if not private_path_exists(pybin()) or not private_path_exists(setup_script):
            raise ValueError("Managed Python or setup entry point is missing or unsafe.")
        subprocess.run([str(pybin()), str(setup_script), "setup"], cwd=ROOT, check=True)

    print("\n" + "═" * 62)
    print("  SHADOW · ONBOARDING")
    print("  Sua instalação. Seus provedores. Suas regras.")
    print("═" * 62)
    print("A configuração local não exige conta remota nem chave de provedor.")
    print("Provedores gratuitos, pagos e endpoints próprios são opcionais.")
    while True:
        print("\nO que você quer fazer?")
        print("  1. Verificar inferência local (Ollama)")
        print("  2. Conectar um provedor do catálogo")
        print("  3. Adicionar uma API própria")
        print("  4. Ver como conectar seus aplicativos")
        print("  5. Finalizar e atualizar a configuração")
        print("  0. Sair")
        choice = input("\nEscolha [0-5]: ").strip()
        if choice == "0":
            print("Onboarding pausado. Suas configurações salvas foram preservadas.")
            return 0
        if choice == "1":
            available, detail = ollama_status()
            print(("[OK] " if available else "[INFO] ") + detail)
            if available and "ainda não há modelos" in detail:
                print("Para começar: ollama pull llama3.2:3b")
            elif not available:
                print("Instale em https://ollama.com/ ou conecte um provedor remoto pelo catálogo.")
        elif choice == "2":
            configure_catalog_interactively()
        elif choice == "3":
            if add_provider(None) == 0:
                refresh(None)
        elif choice == "4":
            print_client_quickstart()
        elif choice == "5":
            refresh(None)
            print("\nPronto. Inicie o serviço com:")
            print("  python scripts/shadow.py start")
            print("Depois descubra os modelos em:")
            print("  GET http://127.0.0.1:4000/v1/models")
            return 0
        else:
            print("Escolha inválida. Use um número de 0 a 5.")


def main():
    # Private machine-readable hooks used by the npm launcher.
    if len(sys.argv) > 1 and sys.argv[1] == "_import_credentials":
        try:
            payload = json.load(sys.stdin)
            return int(save_provider_credentials(payload))
        except (ValueError, json.JSONDecodeError) as error:
            print(f"Credential import rejected: {error}", file=sys.stderr)
            return 2

    # Private bootstrap hook used by setup/onboard; keep it out of public CLI help.
    if len(sys.argv) > 1 and sys.argv[1] == "_finish_setup":
        if not private_path_exists(pybin()):
            print("Environment bootstrap failed: isolated Python is missing.")
            return 2
        setup_script = ROOT / "scripts" / "shadow.py"
        if not private_path_exists(setup_script):
            raise ValueError("Managed setup entry point is missing or unsafe.")
        try:
            if Path(sys.prefix).resolve() != VENV.resolve():
                return subprocess.call([str(pybin()), str(setup_script), "_finish_setup"], cwd=ROOT)
        except OSError:
            pass
        import yaml
        globals()["yaml"] = yaml
        try:
            return int(finish_setup(None))
        except subprocess.CalledProcessError as error:
            print(f"Comando falhou: exit {error.returncode}")
            return int(error.returncode or 1)

    parser = argparse.ArgumentParser(description="Shadow self-hosted multi-provider API")
    sub = parser.add_subparsers(dest="command", required=True)
    for name, fn in [
        ("setup", setup),
        ("configure", configure),
        ("refresh", refresh),
        ("validate", validate),
        ("add-provider", add_provider),
        ("onboard", onboard),
    ]:
        sub.add_parser(name).set_defaults(func=fn)
    run = sub.add_parser("start")
    run.add_argument("--port", type=int, default=4000)
    run.set_defaults(func=start)
    args = parser.parse_args()

    # Bootstrap must work on a clean machine with only Python installed.
    # YAML parsing and runtime commands are delegated to the isolated venv.
    if private_path_exists(pybin()):
        setup_script = ROOT / "scripts" / "shadow.py"
        if not private_path_exists(setup_script):
            raise ValueError("Managed Python entry point is missing or unsafe.")
        try:
            if Path(sys.prefix).resolve() != VENV.resolve():
                return subprocess.call([str(pybin()), str(setup_script), *sys.argv[1:]], cwd=ROOT)
        except OSError:
            pass
    if args.command not in {"setup", "onboard"} and not private_path_exists(pybin()):
        print("Run setup first to install Shadow dependencies.")
        return 2
    if args.command not in {"setup", "onboard"}:
        import yaml
        globals()["yaml"] = yaml
    try:
        return int(args.func(args))
    except subprocess.CalledProcessError as error:
        print(f"Comando falhou: exit {error.returncode}")
        return int(error.returncode or 1)


if __name__ == "__main__":
    raise SystemExit(main())
