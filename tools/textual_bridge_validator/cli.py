"""CLI for the textual bridge validator. Synthetic records only."""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from tools.textual_bridge_validator.validator import assess, parse_record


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
    abstained = False
    for index, row in enumerate(rows):
        record, errors = parse_record(row)
        abstentions: list[str] = []
        structural = False
        fields_present = False
        if record is None:
            malformed = True
        else:
            assessment = assess(record)
            errors = assessment.errors
            abstentions = list(assessment.abstentions)
            structural = assessment.structural_complete
            fields_present = assessment.fields_present
        malformed = malformed or record is None
        rejected = rejected or bool(errors)
        abstained = abstained or bool(abstentions)
        report.append({
            "index": index,
            "passage_id": row.get("passage_id") if type(row) is dict else None,
            "errors": list(errors),
            "abstentions": abstentions,
            "fields_present": fields_present,
            "structural_complete": structural,
            "structural_only": structural,
            "textual_accuracy_verified": False,
            "scientific_pass": False,
            "asankhata_firewall_intact": True,
            "numeric_status": "DIAGNOSTIC_FLOAT_ONLY",
        })
    payload = {
        "ok": not malformed and not rejected and not abstained,
        "structural_complete": bool(report) and all(row["structural_complete"] for row in report),
        "fields_present": bool(report) and all(row["fields_present"] for row in report),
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
            for note in row["abstentions"]:
                print(f"{row['passage_id']}: {note}")
        if payload["ok"]:
            print("STRUCTURAL_ONLY: declaration complete; textual accuracy not verified; scientific_pass=false")
    if malformed:
        return 2
    if rejected:
        return 1
    if abstained:
        return 3
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
