#!/usr/bin/env python3
"""JSON CLI for the cohort-independence and study-design auditor.

Usage:
    python scripts/audit_cohort_independence.py --input studies.json
    python scripts/audit_cohort_independence.py --input studies.json --output report.json

Input: JSON array of study records or {"studies": [...]}.
Output: diagnostic JSON report (scientific_pass always false).

Never uses raw EEG or datasets. All unverified overlaps remain unresolved.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

# Allow running from repo root
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from shared.cohort_independence_audit import audit_payload  # noqa: E402


def main() -> int:
    parser = argparse.ArgumentParser(description="Offline cohort-independence and study-design audit")
    parser.add_argument("--input", "-i", required=True, help="Path to studies JSON")
    parser.add_argument("--output", "-o", help="Path to write report JSON (default: stdout)")
    args = parser.parse_args()

    raw = Path(args.input).read_text(encoding="utf-8")
    try:
        payload = json.loads(raw)
    except json.JSONDecodeError as exc:
        print(json.dumps({"error": f"invalid JSON: {exc}", "scientific_pass": False}), file=sys.stderr)
        return 2

    try:
        report = audit_payload(payload)
    except ValueError as exc:
        print(json.dumps({"error": str(exc), "scientific_pass": False}), file=sys.stderr)
        return 2

    text = json.dumps(report, indent=2, sort_keys=True, allow_nan=False) + "\n"
    if args.output:
        Path(args.output).write_text(text, encoding="utf-8")
    else:
        print(text, end="")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
