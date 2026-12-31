"""Descriptive paired comparisons on explicitly aligned participant summaries."""

import math
from collections.abc import Mapping


def compare_participants(baseline, candidate, *, expected_participants):
    """Compare finite scalar summaries on an independently declared full roster.

    Missing summaries remain missing; no inferential p-value is produced.
    Inputs are declarations, not verified participant identities.
    """
    roster = tuple(expected_participants)
    if (not roster or any(type(p) is not str or not p or p != p.strip() for p in roster)
            or len(set(roster)) != len(roster)):
        raise ValueError("unique canonical participant roster required")
    if not isinstance(baseline, Mapping) or not isinstance(candidate, Mapping):
        raise ValueError("participant mappings required")
    if not set(baseline) <= set(roster) or not set(candidate) <= set(roster):
        raise ValueError("unexpected participant")
    for values in (baseline, candidate):
        if any(type(v) not in (float, int) or not math.isfinite(v) for v in values.values()):
            raise ValueError("summaries must be finite numbers; omit missing entries")
    pairs = {p: float(candidate[p]) - float(baseline[p]) for p in roster
             if p in baseline and p in candidate}
    if not all(math.isfinite(v) for v in pairs.values()):
        raise ValueError("difference outside numerical range")
    mean = math.fsum(v / len(pairs) for v in pairs.values()) if pairs else None
    return {"status": "DESCRIPTIVE_ONLY" if len(pairs) == len(roster) else "ABSTAIN_INCOMPLETE",
            "expected": len(roster), "paired": len(pairs),
            "missing_baseline": [p for p in roster if p not in baseline],
            "missing_candidate": [p for p in roster if p not in candidate],
            "candidate_minus_baseline": pairs, "paired_mean": mean,
            "p_value": None, "evidence_class": "DIAGNOSTIC_FLOAT_ONLY",
            "standing": "HOLD / CONDITIONAL", "scientific_pass": False,
            "asankhata_firewall_intact": True}


def compare_spd_audit(baseline, candidate, *, expected_participants, metric):
    """Extract the same participant metric from two SPD audit results."""
    allowed = {"covariance_mse", "flip_rate", "measured_error", "reconstructed_error",
               "introduced_error_rate", "corrected_error_rate"}
    if metric not in allowed or any(r.get("schema") != "NTS.SPDDecisionPreservation.v1"
                                    for r in (baseline, candidate)):
        raise ValueError("explicit supported SPD audit schema and metric required")
    for key in ("decoder_id", "decoder_estimand_version", "covariance_units", "kind"):
        if not baseline.get(key) or baseline.get(key) != candidate.get(key):
            raise ValueError(f"incompatible {key}")
    return compare_participants({p: row[metric] for p, row in baseline["by_participant"].items()},
                                {p: row[metric] for p, row in candidate["by_participant"].items()},
                                expected_participants=expected_participants)
