"""Offline commands: python -m tools.research_workflow {doctor,demo}."""
import argparse
import json

from .runner import capability_report, run_matched


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=("doctor", "demo", "hcp-demo"))
    args = parser.parse_args(argv)
    if args.command == "doctor":
        print(json.dumps(capability_report(), indent=2, allow_nan=False))
        return 0
    if args.command == "hcp-demo":
        from .lanes import hcp_synthetic_demo
        print(json.dumps(hcp_synthetic_demo(), indent=2, allow_nan=False))
        return 0
    missing = [k for k, v in capability_report()["dependencies"]["matched"].items() if not v]
    if missing:
        print(json.dumps({"status": "ABSTAIN_MISSING_DEPENDENCIES", "missing": missing}))
        return 3
    from .synthetic import make_demo
    positional, keywords = make_demo()
    result = run_matched(*positional, **keywords)
    print(json.dumps(result, indent=2, allow_nan=False))
    return 0 if result["status"] == "DESCRIPTIVE_ONLY" else 3


if __name__ == "__main__":
    raise SystemExit(main())
