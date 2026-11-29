#!/usr/bin/env python3
"""Check that versioned Python/npm lock entries have matching notice rows.

This is an offline inventory-coverage check. It does not interpret license terms,
verify legal compliance, fetch upstream license files, or replace human review.
"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
LOCK_LINE = re.compile(r"^([A-Za-z0-9][A-Za-z0-9_.-]*)==([^\\\s;]+)")


def canonicalize_python_name(value: str) -> str:
    """Apply the PEP 503 normalization used for Python distribution names."""
    return re.sub(r"[-_.]+", "-", value).lower()


def read_python_lock(path: Path) -> set[tuple[str, str]]:
    entries: set[tuple[str, str]] = set()
    for line in path.read_text(encoding="utf-8").splitlines():
        match = LOCK_LINE.match(line)
        if match:
            entries.add((canonicalize_python_name(match.group(1)), match.group(2)))
    return entries


def read_notice_table(
    markdown: str,
    *,
    heading: str,
    display_name: str,
) -> tuple[set[tuple[str, str]], list[str]]:
    """Read a package/version/license-evidence table inside one Markdown section."""
    lines = markdown.splitlines()
    try:
        start = lines.index(heading) + 1
    except ValueError:
        return set(), [f"missing section {heading!r}"]

    end = next((i for i in range(start, len(lines)) if lines[i].startswith("## ")), len(lines))
    entries: set[tuple[str, str]] = set()
    errors: list[str] = []
    for line_number, line in enumerate(lines[start:end], start=start + 1):
        if not line.startswith("|"):
            continue
        cells = [cell.strip() for cell in line.strip().strip("|").split("|")]
        if len(cells) < 3 or not cells[0] or cells[0] in {
            "Distribution", "Additional audio distribution", "Package"
        } or not set(cells[0]) - set("-: "):
            continue
        package, version, license_evidence = cells[:3]
        if not version or not license_evidence:
            errors.append(f"{display_name}: row {line_number} needs both a version and license evidence")
            continue
        if display_name == "npm":
            key = (package.lower(), version)
        else:
            key = (canonicalize_python_name(package), version)
        if key in entries:
            errors.append(f"{display_name}: duplicate notice row {package}=={version}")
        entries.add(key)
    return entries, errors


def _format_entries(entries: set[tuple[str, str]]) -> str:
    return ", ".join(f"{name}=={version}" for name, version in sorted(entries))


def _compare_inventory(
    label: str,
    locked: set[tuple[str, str]],
    noticed: set[tuple[str, str]],
) -> list[str]:
    errors: list[str] = []
    missing = locked - noticed
    extra = noticed - locked
    if missing:
        errors.append(f"{label}: missing notice rows: {_format_entries(missing)}")
    if extra:
        errors.append(f"{label}: notice rows not present in the lock: {_format_entries(extra)}")
    return errors


def validate_notice_coverage(root: Path = ROOT) -> list[str]:
    """Return actionable errors when lockfiles and versioned notice tables diverge."""
    root = root.resolve()
    errors: list[str] = []
    paths = {
        "core_lock": root / "requirements.lock",
        "audio_lock": root / "requirements-audio.lock",
        "npm_lock": root / "package-lock.json",
        "notices": root / "THIRD_PARTY_NOTICES.md",
    }
    for label, path in paths.items():
        if not path.is_file():
            errors.append(f"missing required inventory file: {path.relative_to(root)}")
    if errors:
        return errors

    try:
        core = read_python_lock(paths["core_lock"])
        audio = read_python_lock(paths["audio_lock"])
        package_lock = json.loads(paths["npm_lock"].read_text(encoding="utf-8"))
        markdown = paths["notices"].read_text(encoding="utf-8")
    except (OSError, UnicodeError, json.JSONDecodeError) as exc:
        return [f"cannot read dependency inventory ({type(exc).__name__})"]
    if not core:
        errors.append("Python core lock contains no pinned distributions")
    if not audio:
        errors.append("optional audio lock contains no pinned distributions")

    core_notices, table_errors = read_notice_table(
        markdown,
        heading="## Python runtime packages",
        display_name="Python core",
    )
    errors.extend(table_errors)
    errors.extend(_compare_inventory("Python core", core, core_notices))

    # The optional audio lock deliberately repeats core constraints. Require those
    # shared package versions to stay identical, and list only audio-only additions
    # in the optional audio notice table.
    core_by_name = {name: version for name, version in core}
    audio_by_name = {name: version for name, version in audio}
    for name in sorted(core_by_name.keys() & audio_by_name.keys()):
        if core_by_name[name] != audio_by_name[name]:
            errors.append(
                f"audio lock: {name} version {audio_by_name[name]} differs from core {core_by_name[name]}"
            )
    core_names = set(core_by_name)
    audio_only = {entry for entry in audio if entry[0] not in core_names}
    audio_notices, table_errors = read_notice_table(
        markdown,
        heading="## Optional audio dependency inventory",
        display_name="optional audio",
    )
    errors.extend(table_errors)
    errors.extend(_compare_inventory("optional audio", audio_only, audio_notices))

    try:
        package_entries = package_lock.get("packages")
        if not isinstance(package_entries, dict):
            raise ValueError("package-lock.json has no packages object")
        npm = {
            (package_path.rsplit("node_modules/", 1)[-1].lower(), metadata["version"])
            for package_path, metadata in package_entries.items()
            if "node_modules/" in package_path
            and isinstance(metadata, dict)
            and isinstance(metadata.get("version"), str)
        }
    except (AttributeError, KeyError, TypeError, ValueError) as exc:
        errors.append(f"cannot parse npm dependency inventory ({type(exc).__name__})")
        npm = set()

    if not npm:
        errors.append("npm package lock contains no versioned node_modules entries")
    npm_notices, table_errors = read_notice_table(
        markdown,
        heading="## JavaScript / npm dependency packages",
        display_name="npm",
    )
    errors.extend(table_errors)
    errors.extend(_compare_inventory("npm", npm, npm_notices))

    return errors


def main() -> int:
    failures = validate_notice_coverage()
    if failures:
        for failure in failures:
            print("ERROR: " + failure, file=sys.stderr)
        return 1

    core = read_python_lock(ROOT / "requirements.lock")
    audio = read_python_lock(ROOT / "requirements-audio.lock")
    package_lock = json.loads((ROOT / "package-lock.json").read_text(encoding="utf-8"))
    npm_count = sum(
        1 for package_path, metadata in package_lock["packages"].items()
        if "node_modules/" in package_path and isinstance(metadata, dict) and isinstance(metadata.get("version"), str)
    )
    core_names = {name for name, _version in core}
    audio_only = {entry for entry in audio if entry[0] not in core_names}
    print(
        "Third-party notice coverage OK: "
        f"{len(core)} Python core pins, {len(audio_only)} optional audio additions, "
        f"{npm_count} npm packages; every version has a matching license-evidence row."
    )
    print("This check validates inventory coverage only; license terms still require human review.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
