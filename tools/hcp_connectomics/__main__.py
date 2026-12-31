"""Metadata-only CLI. No MRI loading, downloads or access authorization."""
import argparse
import json
from pathlib import Path

from .ledger import audit_records, plan_family_split, plan_site_holdout, pair_releases


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("inventory")
    sub.add_parser("external-inventory", help="show public metadata compatibility limitations")
    sub.add_parser("demo", help="run synthetic-only end-to-end smoke test")
    p = sub.add_parser("preflight", help="check private metadata only; never authorizes MRI access")
    p.add_argument("manifest", type=Path)
    p.add_argument("--protocol", type=Path, required=True)
    p.add_argument("--protocol-sha256", required=True)
    p.add_argument("--roster-sha256", required=True)
    p.add_argument("--eligibility-sha256", required=True)
    for name in ("audit", "split", "site", "pair"):
        p = sub.add_parser(name)
        p.add_argument("metadata", type=Path, help="local JSON list of declared records")
        if name == "site":
            p.add_argument("--site", required=True)
        if name == "pair":
            for field in ("left", "right", "left-pipeline", "right-pipeline"):
                p.add_argument("--" + field, required=True)
    args = parser.parse_args()
    try:
        if args.command == "preflight":
            from .preflight import preflight, read_manifest
            result = preflight(read_manifest(args.manifest), protocol_path=args.protocol,
                               expected_protocol_sha256=args.protocol_sha256,
                               expected_roster_sha256=args.roster_sha256,
                               expected_eligibility_sha256=args.eligibility_sha256)
        elif args.command == "demo":
            from .demo import synthetic_demo
            result = synthetic_demo()
        elif args.command == "inventory":
            result = json.loads(Path(__file__).with_name("releases.json").read_text(encoding="utf-8"))
        elif args.command == "external-inventory":
            result = json.loads(Path(__file__).with_name("external_candidates.json").read_text(encoding="utf-8"))
        else:
            records = json.loads(args.metadata.read_text(encoding="utf-8"))
            if args.command == "audit":
                result = audit_records(records)
            elif args.command == "split":
                result = plan_family_split(records)
            elif args.command == "site":
                result = plan_site_holdout(records, site=args.site)
            else:
                result = pair_releases(records, left=args.left, right=args.right,
                                       left_pipeline=args.left_pipeline, right_pipeline=args.right_pipeline)
    except (OSError, ValueError, TypeError) as exc:
        parser.exit(2, f"invalid metadata: {exc}\n")
    print(json.dumps(result, indent=2, sort_keys=True, allow_nan=False))
    return 3 if result.get("status") == "ABSTAIN" else 0


if __name__ == "__main__":
    raise SystemExit(main())
