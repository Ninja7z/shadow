#!/usr/bin/env python3
"""Build a reproducible one-row-per-alert-key CSV from Socket scan-view JSON."""
from __future__ import annotations

import argparse
import csv
import json
from collections import Counter
from pathlib import Path
from typing import Any

FIELDS = (
    "alert_key",
    "ecosystem",
    "package",
    "version",
    "alert_type",
    "category",
    "severity",
    "policy_action",
    "policy_source",
    "occurrences",
    "package_record_id_count",
    "manifest_files",
    "file_locations",
    "props_json",
    "props_variants_json",
    "review_status",
)


def _package_name(package: dict[str, Any]) -> str:
    name = str(package.get("name") or "")
    namespace = str(package.get("namespace") or "").strip("/")
    return f"{namespace}/{name}" if namespace else name


def _manifest_files(package: dict[str, Any]) -> set[str]:
    files: set[str] = set()
    entries = package.get("manifestFiles") or []
    if not isinstance(entries, list):
        raise ValueError("Socket manifestFiles must be a list")
    for entry in entries:
        if isinstance(entry, dict) and entry.get("file"):
            files.add(str(entry["file"]))
    return files


def _file_location(alert: dict[str, Any]) -> str | None:
    file_name = str(alert.get("file") or "").strip()
    if not file_name:
        return None
    start = alert.get("start")
    end = alert.get("end")
    if start is not None and end is not None:
        return f"{file_name}:{start}-{end}"
    if start is not None:
        return f"{file_name}:{start}"
    if end is not None:
        return f"{file_name}:-{end}"
    return file_name


def _props_information_score(value: Any) -> int:
    """Score a props value; every distinct variant is also retained separately."""
    if value is None or value == "":
        return 0
    if isinstance(value, dict):
        return sum(_props_information_score(item) for item in value.values())
    if isinstance(value, list):
        return sum(_props_information_score(item) for item in value)
    return 1


def _metadata(package: dict[str, Any], alert: dict[str, Any]) -> tuple[str, ...]:
    action_source = alert.get("actionSource") or {}
    if not isinstance(action_source, dict):
        action_source = {}
    return (
        str(package.get("type") or ""),
        _package_name(package),
        str(package.get("version") or ""),
        str(alert.get("type") or ""),
        str(alert.get("category") or ""),
        str(alert.get("severity") or ""),
        str(alert.get("action") or ""),
        str(action_source.get("type") or ""),
    )


def build_ledger(payload: dict[str, Any]) -> tuple[list[dict[str, str]], dict[str, Any]]:
    """Aggregate repeated package-record occurrences without losing evidence.

    Socket scan-view exports repeat package identities across manifest records.
    The stable alert.key is the ledger primary key. Inconsistent metadata for
    one key is rejected rather than silently selecting an arbitrary row.
    """
    packages = payload.get("data")
    if not isinstance(packages, list):
        raise ValueError("Socket export must contain a data array")

    package_ids: set[tuple[str, str, str, str]] = set()
    findings: dict[str, dict[str, Any]] = {}
    occurrences = 0
    for package in packages:
        if not isinstance(package, dict):
            raise ValueError("Socket package records must be objects")
        if package.get("id") is None:
            raise ValueError("Socket package record is missing its stable record id")

        ecosystem = str(package.get("type") or "")
        namespace = str(package.get("namespace") or "")
        name = str(package.get("name") or "")
        version = str(package.get("version") or "")
        package_ids.add((ecosystem, namespace, name, version))

        alerts = package.get("alerts") or []
        if not isinstance(alerts, list):
            raise ValueError("Socket package alerts must be a list")

        for alert in alerts:
            if not isinstance(alert, dict):
                raise ValueError("Socket alert records must be objects")
            occurrences += 1
            alert_key = alert.get("key")
            if not alert_key:
                raise ValueError("Socket alert is missing its stable alert key")

            alert_key = str(alert_key)
            metadata = _metadata(package, alert)
            row = findings.get(alert_key)
            if row is None:
                row = {
                    "alert_key": alert_key,
                    "metadata": metadata,
                    "props_json": "{}",
                    "props_score": 0,
                    "props_variants": {},
                    "occurrences": 0,
                    "package_record_ids": set(),
                    "manifest_files": set(),
                    "file_locations": set(),
                }
                findings[alert_key] = row
            elif row["metadata"] != metadata:
                raise ValueError(
                    f"Socket alert key {alert_key!r} has inconsistent package or alert metadata"
                )

            props = alert.get("props") or {}
            props_json = json.dumps(props, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
            score = _props_information_score(props)
            if score > row["props_score"]:
                row["props_json"] = props_json
                row["props_score"] = score
            row["props_variants"][props_json] = props
            row["occurrences"] += 1
            record_id = package.get("id")
            if record_id is not None:
                row["package_record_ids"].add(str(record_id))
            row["manifest_files"].update(_manifest_files(package))
            location = _file_location(alert)
            if location:
                row["file_locations"].add(location)

    rows: list[dict[str, str]] = []
    for item in sorted(
        findings.values(),
        key=lambda value: (
            value["metadata"][3],
            value["metadata"][0],
            value["metadata"][1],
            value["metadata"][2],
            value["alert_key"],
        ),
    ):
        (
            ecosystem,
            package,
            version,
            alert_type,
            category,
            severity,
            policy_action,
            policy_source,
        ) = item["metadata"]
        rows.append(
            {
                "alert_key": item["alert_key"],
                "ecosystem": ecosystem,
                "package": package,
                "version": version,
                "alert_type": alert_type,
                "category": category,
                "severity": severity,
                "policy_action": policy_action,
                "policy_source": policy_source,
                "occurrences": str(item["occurrences"]),
                "package_record_id_count": str(len(item["package_record_ids"])),
                "manifest_files": ";".join(sorted(item["manifest_files"])),
                "file_locations": ";".join(sorted(item["file_locations"])),
                "props_json": item["props_json"],
                "props_variants_json": json.dumps(
                    list(item["props_variants"].values()),
                    sort_keys=True,
                    separators=(",", ":"),
                    ensure_ascii=False,
                ),
                "review_status": "OPEN",
            }
        )

    type_counts = Counter(row["alert_type"] for row in rows)
    category_counts = Counter(row["category"] for row in rows)
    summary = {
        "raw_package_records": len(packages),
        "unique_package_identities": len(package_ids),
        "alert_occurrences": occurrences,
        "unique_alert_keys": len(rows),
        "unique_ids_by_type": dict(sorted(type_counts.items())),
        "unique_ids_by_category": dict(sorted(category_counts.items())),
        "alert_keys_with_multiple_props_variants": sum(
            1 for item in findings.values() if len(item["props_variants"]) > 1
        ),
        "all_ids_policy_ignored": bool(rows)
        and all(row["policy_action"] == "ignore" for row in rows),
        "all_ids_org_policy": bool(rows)
        and all(row["policy_source"] == "org-policy" for row in rows),
        "all_rows_open": bool(rows)
        and all(row["review_status"] == "OPEN" for row in rows),
    }
    return rows, summary


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input", type=Path, help="Raw Socket scan-view JSON export")
    parser.add_argument("csv_output", type=Path, help="Destination CSV ledger")
    parser.add_argument("--summary", type=Path, help="Optional JSON summary destination")
    args = parser.parse_args()

    payload = json.loads(args.input.read_text(encoding="utf-8"))
    rows, summary = build_ledger(payload)
    args.csv_output.parent.mkdir(parents=True, exist_ok=True)
    with args.csv_output.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=FIELDS, lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)
    if args.summary:
        args.summary.parent.mkdir(parents=True, exist_ok=True)
        args.summary.write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(summary, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
