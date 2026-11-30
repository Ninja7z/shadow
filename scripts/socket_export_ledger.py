#!/usr/bin/env python3
"""Create a one-row-per-Socket-alert ledger from `socket scan view --json`."""
from __future__ import annotations

import argparse
import csv
import json
from collections import Counter
from pathlib import Path
from typing import Any

FIELDS = (
    "finding_id", "type", "category", "severity", "action", "action_source",
    "occurrences", "packages", "locations", "props_json", "disposition",
)


def build_ledger(payload: dict[str, Any]) -> tuple[list[dict[str, str]], dict[str, Any]]:
    packages = payload.get("data")
    if not isinstance(packages, list):
        raise ValueError("Socket export must contain a data array")
    findings: dict[str, dict[str, Any]] = {}
    package_ids: set[tuple[str, str, str, str]] = set()
    occurrences = 0
    for package in packages:
        if not isinstance(package, dict):
            continue
        ecosystem = str(package.get("type") or "")
        namespace = str(package.get("namespace") or "")
        name = str(package.get("name") or "")
        version = str(package.get("version") or "")
        package_id = (ecosystem, namespace, name, version)
        package_ids.add(package_id)
        package_label = f"{ecosystem}:{namespace + '/' if namespace else ''}{name}@{version}"
        for alert in package.get("alerts") or []:
            if not isinstance(alert, dict):
                continue
            occurrences += 1
            finding_id = alert.get("key")
            if not finding_id:
                continue
            row = findings.setdefault(str(finding_id), {
                "finding_id": str(finding_id), "type": str(alert.get("type") or ""),
                "category": str(alert.get("category") or ""),
                "severity": str(alert.get("severity") or ""),
                "action": str(alert.get("action") or ""),
                "action_source": str((alert.get("actionSource") or {}).get("type") or ""),
                "occurrences": 0, "packages": set(), "locations": set(),
                "props": alert.get("props") or {},
            })
            row["occurrences"] += 1
            row["packages"].add(package_label)
            row["locations"].add(f"{package_label}:{alert.get('file') or ''}:{alert.get('start', '')}-{alert.get('end', '')}")
    rows: list[dict[str, str]] = []
    for item in sorted(findings.values(), key=lambda value: (value["type"], value["finding_id"])):
        rows.append({
            "finding_id": item["finding_id"], "type": item["type"],
            "category": item["category"], "severity": item["severity"],
            "action": item["action"], "action_source": item["action_source"],
            "occurrences": str(item["occurrences"]),
            "packages": " | ".join(sorted(item["packages"])),
            "locations": " | ".join(sorted(item["locations"])),
            "props_json": json.dumps(item["props"], sort_keys=True, separators=(",", ":")),
            "disposition": "OPEN: individual evidence review required",
        })
    counts = Counter(row["type"] for row in rows)
    summary = {
        "raw_package_records": len(packages), "unique_packages": len(package_ids),
        "alert_occurrences": occurrences, "unique_finding_ids": len(rows),
        "unique_ids_by_type": dict(sorted(counts.items())),
        "all_ids_action_ignore": bool(rows) and all(row["action"] == "ignore" for row in rows),
        "all_ids_policy_action": bool(rows) and all(row["action_source"] == "org-policy" for row in rows),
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
        writer = csv.DictWriter(handle, fieldnames=FIELDS)
        writer.writeheader()
        writer.writerows(rows)
    if args.summary:
        args.summary.parent.mkdir(parents=True, exist_ok=True)
        args.summary.write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(summary, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
