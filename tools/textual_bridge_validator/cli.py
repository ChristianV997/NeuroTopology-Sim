"""CLI for the textual bridge validator. Synthetic records only."""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from tools.textual_bridge_validator.validator import load_records, validate


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Validate textual bridge records. Does not accept science.")
    parser.add_argument("path", type=Path, help="JSON file of synthetic bridge records")
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args(argv)
    try:
        records = load_records(args.path)
    except (OSError, ValueError, KeyError, TypeError, json.JSONDecodeError) as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 2
    report = []
    failed = False
    for index, record in enumerate(records):
        errors = validate(record)
        failed = failed or bool(errors)
        report.append({
            "index": index,
            "passage_id": record.passage_id,
            "errors": errors,
            "scientific_pass": False,
            "asankhata_firewall_intact": True,
            "numeric_status": "DIAGNOSTIC_FLOAT_ONLY",
        })
    payload = {"ok": not failed, "results": report, "scientific_pass": False}
    if args.json:
        print(json.dumps(payload, indent=2))
    else:
        for row in report:
            if row["errors"]:
                print(f"{row['passage_id']}: " + "; ".join(row["errors"]))
        if not failed:
            print("STRUCTURAL_ONLY: no bridge-record errors; scientific_pass=false")
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
