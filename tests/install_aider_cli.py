#!/usr/bin/env python3
"""Install the pinned Aider E2E CLI in a disposable isolated venv."""
from __future__ import annotations

import os
import shutil
import subprocess
import tempfile
import venv
from pathlib import Path, PurePath, PurePosixPath, PureWindowsPath


def venv_executables(root: Path, *, windows: bool | None = None) -> tuple[PurePath, PurePath]:
    if windows is None:
        windows = os.name == "nt"
    root_path = PureWindowsPath(root) if windows else PurePosixPath(root)
    scripts = root_path / ("Scripts" if windows else "bin")
    python = scripts / ("python.exe" if windows else "python")
    return python, scripts


def main() -> int:
    runner_temp = Path(os.environ.get("RUNNER_TEMP") or tempfile.gettempdir())
    venv_root = runner_temp / "shadow-client-aider-venv"
    if venv_root.exists():
        shutil.rmtree(venv_root)
    venv.EnvBuilder(with_pip=True, clear=True).create(venv_root)
    python, scripts = venv_executables(venv_root)
    subprocess.run(
        [
            str(python), "-m", "pip", "install",
            "--disable-pip-version-check", "--no-input", "--only-binary=:all:",
            "aider-chat==0.86.2",
        ],
        check=True,
    )
    github_path = os.environ.get("GITHUB_PATH")
    if github_path:
        with Path(github_path).open("a", encoding="utf-8") as stream:
            stream.write(str(scripts) + os.linesep)
    print(f"Installed aider-chat==0.86.2 in isolated runner venv: {venv_root}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
