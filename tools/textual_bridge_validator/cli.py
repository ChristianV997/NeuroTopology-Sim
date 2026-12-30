"""CLI for the textual bridge validator. Synthetic records only."""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from tools.textual_bridge_validator.validator import parse_record


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Check textual bridge declarations. A pass is structural only."
    )
    parser.add_argument("path", type=Path, help="JSON file of synthetic bridge records")
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args(argv)
    try:
        raw = json.loads(args.path.read_text(encoding="utf-8"))
        rows = raw["records"] if type(raw) is dict else raw
        if type(rows) is not list:
            raise ValueError("records must be a list")
    except (OSError, ValueError, KeyError, TypeError, json.JSONDecodeError) as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 2
    report = []
    malformed = False
    rejected = False
    for index, row in enumerate(rows):
        record, errors = parse_record(row)
        malformed = malformed or record is None
        rejected = rejected or bool(errors)
        report.append({
            "index": index,
            "passage_id": row.get("passage_id") if type(row) is dict else None,
            "errors": list(errors),
            "structural_only": record is not None and not errors,
            "textual_accuracy_verified": False,
            "scientific_pass": False,
            "asankhata_firewall_intact": True,
            "numeric_status": "DIAGNOSTIC_FLOAT_ONLY",
        })
    payload = {
        "ok": not malformed and not rejected,
        "structural_only": not malformed and not rejected,
        "textual_accuracy_verified": False,
        "scientific_pass": False,
        "results": report,
    }
    if args.json:
        print(json.dumps(payload, indent=2))
    else:
        for row in report:
            if row["errors"]:
                print(f"{row['passage_id']}: " + "; ".join(row["errors"]))
        if payload["ok"]:
            print("STRUCTURAL_ONLY: declaration complete; textual accuracy not verified; scientific_pass=false")
    if malformed:
        return 2
    return 1 if rejected else 0


if __name__ == "__main__":
    raise SystemExit(main())
