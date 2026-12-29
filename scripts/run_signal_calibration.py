#!/usr/bin/env python3
"""Run every covered signal measurement against synthetic nulls and known effects.

python scripts/run_signal_calibration.py --output outputs/signal_calibration.json
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

_ROOT = Path(__file__).resolve().parents[1]
if str(_ROOT) not in sys.path:
    sys.path.insert(0, str(_ROOT))

from analysis.null_calibration import signal_cases, signal_harness
from analysis.null_calibration.json_util import dumps_strict


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Signal measurement calibration on synthetic data.")
    parser.add_argument("--output", required=True, type=Path, help="JSON report; Markdown is written beside it")
    parser.add_argument("--seed", type=int, default=0)
    parser.add_argument("--trials", type=int, default=200)
    parser.add_argument("--calibration", type=int, default=199)
    parser.add_argument("--alpha", type=float, default=0.05)
    parser.add_argument("--case", action="append", help="run only this case (repeatable)")
    args = parser.parse_args(argv)

    cases = signal_cases.all_cases()
    if args.case:
        unknown = set(args.case) - {c.name for c in cases}
        if unknown:
            parser.error(f"unknown case: {', '.join(sorted(unknown))}")
        cases = [c for c in cases if c.name in args.case]
    report = signal_harness.run_all(
        cases, seed=args.seed, n_calibration=args.calibration, n_trials=args.trials,
        alpha=args.alpha, not_covered=signal_cases.NOT_COVERED,
    )
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(dumps_strict(report), encoding="utf-8")
    args.output.with_suffix(".md").write_text(signal_harness.to_markdown(report), encoding="utf-8")
    print(f"{report['n_cases']} measurements: {report['verdict_counts']} (synthetic; scientific_pass=False)")
    return 1 if report["verdict_counts"].get("ERROR") else 0


if __name__ == "__main__":
    raise SystemExit(main())
