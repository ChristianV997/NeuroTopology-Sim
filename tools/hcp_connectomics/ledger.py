"""Declared identity, QC and release-pair accounting; no file or network access."""
from collections import Counter, defaultdict
import hashlib
import unicodedata

_MISSING = {"unknown", "none", "null", "n/a", "missing"}
_FIELDS = ("record_id", "participant", "family", "visit", "session", "run", "acquisition",
           "release", "pipeline", "modality", "qc", "qc_reason")


def _name(x):
    return isinstance(x, str) and bool(x) and x == x.strip() and x.lower() not in _MISSING


def _canonical_id(x):
    # Reject ambiguous representations; normalization cannot establish identity.
    return _name(x) and x.isascii() and unicodedata.normalize("NFKC", x) == x and x.isprintable()


def audit_records(records):
    """Check canonical declared IDs across all releases before any fitting.

    Acquisition is a cross-release canonical ID, not a byte hash. A record
    represents one acquisition derivative per release and pipeline. Family IDs require authorized,
    independently verified crosswalks for any real analysis.
    """
    if not isinstance(records, (list, tuple)):
        raise ValueError("records must be a sequence")
    issues, ids, copies = [], set(), set()
    split_missing = []
    people, acquisitions, sites, groups = {}, {}, {}, defaultdict(set)
    counts = Counter()
    for i, row in enumerate(records):
        if not isinstance(row, dict):
            issues.append({"code": "MALFORMED", "row": i})
            continue
        missing = [k for k in _FIELDS if not (_name(row.get(k)) or
                   (k == "qc" and row.get(k) == "unknown"))]
        if missing:
            issues.append({"code": "MISSING_FIELD", "row": i, "fields": missing})
            continue
        if any(not _canonical_id(row[k]) for k in ("record_id", "participant", "family", "acquisition")):
            issues.append({"code": "NONCANONICAL_ID", "row": i})
            continue
        if row["qc"] not in {"pass", "fail", "unknown"}:
            issues.append({"code": "INVALID_QC", "row": i})
            continue
        rid, p, f, a = (row[k] for k in ("record_id", "participant", "family", "acquisition"))
        if rid in ids:
            issues.append({"code": "DUPLICATE_RECORD", "row": i})
        ids.add(rid)
        copy = (row["release"], row["pipeline"], a)
        if copy in copies:
            issues.append({"code": "DUPLICATE_RELEASE_ACQUISITION", "row": i})
        copies.add(copy)
        if p in people and people[p] != f:
            issues.append({"code": "FAMILY_CONFLICT", "row": i})
        people[p] = f
        identity = (p, row["visit"], row["session"], row["run"], row["modality"])
        if a in acquisitions and acquisitions[a] != identity:
            issues.append({"code": "ACQUISITION_CONFLICT", "row": i})
        acquisitions[a] = identity
        if "site" in row:
            site = row["site"]
            if not _canonical_id(site):
                issues.append({"code": "INVALID_SITE", "row": i})
            elif a in sites and sites[a] != site:
                issues.append({"code": "ACQUISITION_SITE_CONFLICT", "row": i})
            else:
                sites[a] = site
        split = row.get("split")
        if split is None:
            split_missing.append(i)
        if split is not None:
            if not isinstance(split, str) or split not in {"train", "validation", "test"}:
                issues.append({"code": "INVALID_SPLIT", "row": i})
            else:
                groups[("family", f)].add(split)
                groups[("participant", p)].add(split)
                groups[("acquisition", a)].add(split)
        counts[(row["release"], row["pipeline"], row["qc"])] += 1
        if row["qc"] == "unknown":
            issues.append({"code": "QC_UNKNOWN", "row": i})
    for (kind, _), values in groups.items():
        if len(values) > 1:
            issues.append({"code": "SPLIT_LEAKAGE", "kind": kind})
    if groups and split_missing:
        issues.append({"code": "PARTIAL_SPLIT", "rows": split_missing})
    if not records:
        issues.append({"code": "EMPTY"})
    return {"status": "ABSTAIN" if issues else "DECLARED_CONSISTENT",
            "records": len(records), "participants": len(people), "families": len(set(people.values())),
            "qc_ledger": [{"release": r, "pipeline": p, "qc": q, "n": n}
                          for (r, p, q), n in sorted(counts.items())],
            "issues": issues, "identity_verified": False, "scientific_pass": False}


def plan_family_split(records, *, seed=20261231, test_fraction=0.2):
    """Deterministic family partition; not stratified. Freeze before fitting."""
    if type(seed) is not int or seed < 0 or not 0 < test_fraction < 1:
        raise ValueError("nonnegative integer seed and fraction in (0,1) required")
    if any(isinstance(r, dict) and r.get("split") is not None for r in records):
        raise ValueError("existing split cannot be overwritten")
    audit = audit_records(records)
    if audit["status"] != "DECLARED_CONSISTENT":
        return {"status": "ABSTAIN", "audit": audit}
    families = {r["family"] for r in records}
    if len(families) < 2:
        return {"status": "ABSTAIN", "reason": "TOO_FEW_FAMILIES"}
    order = sorted(families, key=lambda f: (hashlib.sha256(f"{seed}:{f}".encode()).digest(), f))
    n = max(1, min(len(order) - 1, round(len(order) * test_fraction)))
    test = set(order[:n])
    planned = [dict(r, split="test" if r["family"] in test else "train") for r in records]
    return {"status": "PLANNED_DECLARED", "records": planned, "seed": seed,
            "audit": audit_records(planned), "scientific_pass": False}


def plan_site_holdout(records, *, site):
    """Hold out a declared site and purge its relatives from training."""
    audit = audit_records(records)
    if audit["status"] != "DECLARED_CONSISTENT":
        return {"status": "ABSTAIN", "audit": audit}
    if not _name(site) or any(not _name(r.get("site")) or r.get("split") is not None for r in records):
        raise ValueError("complete site IDs and no pre-existing split required")
    held = {r["family"] for r in records if r["site"] == site}
    planned, purged = [], []
    for r in records:
        if r["site"] == site:
            planned.append(dict(r, split="test"))
        elif r["family"] in held:
            purged.append(r["record_id"])
        else:
            planned.append(dict(r, split="train"))
    if not held or {r["split"] for r in planned} != {"train", "test"}:
        return {"status": "ABSTAIN", "reason": "INSUFFICIENT_SITE_SUPPORT", "purged_records": purged}
    checked = audit_records(planned)
    if checked["status"] != "DECLARED_CONSISTENT":
        return {"status": "ABSTAIN", "audit": checked, "purged_records": sorted(purged)}
    return {"status": "PLANNED_DECLARED", "records": planned, "purged_records": sorted(purged),
            "audit": checked, "scientific_pass": False}


def pair_releases(records, *, left, right, left_pipeline, right_pipeline, expected_acquisitions=None):
    """Account for both sides of each canonical acquisition, including QC failures."""
    if left == right or not all(_name(x) for x in (left, right, left_pipeline, right_pipeline)):
        raise ValueError("distinct releases and explicit pipeline names required")
    audit = audit_records(records)
    if audit["status"] != "DECLARED_CONSISTENT":
        return {"status": "ABSTAIN", "audit": audit, "pairs": []}
    by_acq = defaultdict(dict)
    unselected = []
    if expected_acquisitions is not None:
        if (not isinstance(expected_acquisitions, (list, tuple))
                or any(not _canonical_id(a) for a in expected_acquisitions)
                or len(set(expected_acquisitions)) != len(expected_acquisitions)):
            raise ValueError("expected acquisitions must be unique canonical IDs")
        for acquisition in expected_acquisitions:
            by_acq[acquisition]  # preserve acquisitions absent in both releases
    expected = None if expected_acquisitions is None else set(expected_acquisitions)
    unexpected = set()
    for row in records:
        if (row["release"], row["pipeline"]) in {(left, left_pipeline), (right, right_pipeline)}:
            if expected is not None and row["acquisition"] not in expected:
                unexpected.add(row["acquisition"])
                continue
            by_acq[row["acquisition"]][row["release"]] = row
        else:
            unselected.append(row["record_id"])
    pairs = []
    for acq, sides in sorted(by_acq.items()):
        a, b = sides.get(left), sides.get(right)
        state = ("MISSING_BOTH" if a is None and b is None else
                 "MISSING_LEFT" if a is None else "MISSING_RIGHT" if b is None else
                 "QC_EXCLUDED" if a["qc"] != "pass" or b["qc"] != "pass" else "PAIRED")
        pairs.append({"acquisition": acq, "left_record": a["record_id"] if a else None,
                      "right_record": b["record_id"] if b else None,
                      "left_qc": a["qc"] if a else None, "right_qc": b["qc"] if b else None,
                      "status": state})
    return {"status": "DECLARED_PAIRS" if not unexpected and any(p["status"] == "PAIRED" for p in pairs) else "ABSTAIN",
            "counts": dict(Counter(p["status"] for p in pairs)), "pairs": pairs,
            "unselected_records": sorted(unselected),
            "unexpected_acquisitions": sorted(unexpected),
            "roster_status": "DECLARED_ROSTER" if expected_acquisitions is not None else "OBSERVED_ONLY",
            "identity_verified": False, "scientific_pass": False}
