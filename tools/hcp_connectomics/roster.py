"""Freeze family assignment before QC; reconcile every declared participant.

Hashes bind declarations, not actual identities, permissions or source files.
Keep real rosters and exclusion ledgers outside the repository.
"""
import hashlib
import json

from .ledger import _canonical_id


def freeze_roster(roster, *, seed, test_fraction):
    """Return a stable split on the full pre-QC participant roster."""
    if (not isinstance(roster, (list, tuple)) or not roster
            or type(seed) is not int or seed < 0
            or isinstance(test_fraction, bool) or not isinstance(test_fraction, (int, float))
            or not 0 < test_fraction < 1):
        raise ValueError("full roster, nonnegative seed and fraction in (0,1) required")
    people = {}
    for row in roster:
        if (not isinstance(row, dict) or not _canonical_id(row.get("participant"))
                or not _canonical_id(row.get("family")) or row["participant"] in people):
            raise ValueError("unique canonical participants and known families required")
        people[row["participant"]] = row["family"]
    families = sorted(set(people.values()),
                      key=lambda f: (hashlib.sha256(f"{seed}:{f}".encode()).digest(), f))
    if len(families) < 2:
        raise ValueError("at least two families required")
    n = max(1, min(len(families) - 1, round(len(families) * test_fraction)))
    test = set(families[:n])
    rows = [{"participant": p, "family": f, "split": "test" if f in test else "train"}
            for p, f in sorted(people.items())]
    payload = json.dumps({"schema": "NTS.HCPFamilyRoster.v1", "seed": seed,
                          "test_fraction": test_fraction, "rows": rows},
                         sort_keys=True, separators=(",", ":"), allow_nan=False).encode()
    return {"rows": rows, "sha256": hashlib.sha256(payload).hexdigest(),
            "scientific_pass": False}


def reconcile_roster(roster, eligibility, records, *, seed, test_fraction, expected_sha256,
                     expected_eligibility_sha256=None):
    """Check a separately pinned full roster and exhaustive QC decisions.

    Eligibility is a participant -> {status: eligible|excluded, reason: str} map.
    Only eligible participants may appear in the scoring rows, exactly once.
    """
    frozen = freeze_roster(roster, seed=seed, test_fraction=test_fraction)
    if not isinstance(expected_sha256, str) or frozen["sha256"] != expected_sha256:
        raise ValueError("full roster differs from independently pinned digest")
    expected = {r["participant"]: r for r in frozen["rows"]}
    if not isinstance(eligibility, dict) or set(eligibility) != set(expected):
        raise ValueError("eligibility must account for every frozen participant")
    for decision in eligibility.values():
        if (not isinstance(decision, dict) or decision.get("status") not in ("eligible", "excluded")
                or not isinstance(decision.get("reason"), str) or not decision["reason"].strip()):
            raise ValueError("explicit eligibility status and reason required")
    ledger = {p: {k: d[k] for k in ('status', 'reason')} for p, d in eligibility.items()}
    raw = json.dumps({'schema': 'NTS.HCPEligibility.v1', 'roster_sha256': frozen['sha256'],
                      'eligibility': ledger}, sort_keys=True, separators=(',', ':'),
                     allow_nan=False).encode()
    eligibility_sha256 = hashlib.sha256(raw).hexdigest()
    if expected_eligibility_sha256 is not None and expected_eligibility_sha256 != eligibility_sha256:
        raise ValueError("eligibility differs from independently pinned digest")
    eligible = {p for p, d in eligibility.items() if d["status"] == "eligible"}
    if not isinstance(records, (list, tuple)) or any(not isinstance(r, dict) for r in records):
        raise ValueError("scoring records required")
    seen = set()
    for row in records:
        p = row.get("participant")
        if not _canonical_id(p) or p not in eligible or p in seen:
            raise ValueError("scoring rows must contain each eligible participant once")
        seen.add(p)
        if any(row.get(k) != expected[p][k] for k in ("family", "split")):
            raise ValueError("scoring family or split differs from frozen full roster")
    if seen != eligible:
        raise ValueError("eligible participants missing from scoring rows")
    counts = {split: {"assigned": 0, "eligible": 0, "excluded": 0} for split in ("train", "test")}
    for p, row in expected.items():
        counts[row["split"]]["assigned"] += 1
        counts[row["split"]][eligibility[p]["status"]] += 1
    return {"sha256": frozen["sha256"], "eligibility_sha256": eligibility_sha256,
            "counts": counts, "identity_verified": False,
            "scientific_pass": False}
