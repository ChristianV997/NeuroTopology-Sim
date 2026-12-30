"""Participant-paired yes/no SDT contrasts and bounded rival diagnostics.

Offline only. Assignment/target rosters must be supplied independently of
responses. Estimates describe equal-weight participants, not pooled trials.
"""
from __future__ import annotations

import argparse
import json
import math
import random
from dataclasses import asdict, dataclass
from typing import Iterable

from .measurement import BinaryTrial, SDT, signal_detection


@dataclass(frozen=True)
class TrialSpec:
    participant: str
    trial_id: str  # unique within participant, across conditions
    condition: str
    target: bool


@dataclass(frozen=True)
class TrialResponse:
    participant: str
    trial_id: str
    response: bool | None  # None explicitly records an omission


@dataclass(frozen=True)
class ParticipantPair:
    participant: str
    reference: SDT
    comparison: SDT
    d_prime_difference: float | None
    criterion_difference: float | None


@dataclass(frozen=True)
class PairedResult:
    reference: str
    comparison: str
    participants: tuple[ParticipantPair, ...]
    d_prime_difference: float | None
    criterion_difference: float | None
    d_prime_interval: tuple[float, float] | None
    criterion_interval: tuple[float, float] | None
    decision: str
    reason: str
    d_prime_margin: float
    criterion_margin: float
    bootstrap_draws: int
    seed: int
    scientific_pass: bool = False


def _id(value: object) -> bool:
    return type(value) is str and bool(value) and value == value.strip()


def _margin(value: object) -> bool:
    return (type(value) in (float, int) and 0 <= value <= 1e6
            and math.isfinite(value))


def _quantile(sorted_values: list[float], q: float) -> float:
    pos = (len(sorted_values) - 1) * q
    lo = int(pos)
    return sorted_values[lo] + (sorted_values[min(lo + 1, len(sorted_values) - 1)]
                                - sorted_values[lo]) * (pos - lo)


def _region(interval: tuple[float, float], margin: float) -> str:
    low, high = interval
    if low > margin or high < -margin:
        return "different"
    if low > -margin and high < margin:
        return "equivalent"
    return "uncertain"


def paired_sdt(
    roster: Iterable[TrialSpec], responses: Iterable[TrialResponse], *,
    reference: str, comparison: str, d_prime_margin: float,
    criterion_margin: float, seed: int = 0, bootstrap: int = 2000,
) -> PairedResult:
    """Estimate comparison-minus-reference within each participant.

    Per-condition SDT is shown, but omissions, unbalanced/sparse classes,
    boundary rates and degenerate bootstrap intervals prevent a rival decision.
    Percentile intervals resample participant pairs; coverage is approximate.
    """
    if not _id(reference) or not _id(comparison) or reference == comparison:
        raise ValueError("distinct canonical condition names required")
    if not _margin(d_prime_margin) or not _margin(criterion_margin):
        raise ValueError("finite nonnegative practical margins required")
    if type(seed) is not int or type(bootstrap) is not int or not 100 <= bootstrap <= 100000:
        raise ValueError("integer seed and 100..100000 bootstrap draws required")
    specs: dict[tuple[str, str], TrialSpec] = {}
    for spec in roster:
        if (not isinstance(spec, TrialSpec) or not _id(spec.participant)
                or not _id(spec.trial_id) or spec.condition not in (reference, comparison)
                or type(spec.target) is not bool):
            raise ValueError("invalid trial specification")
        key = (spec.participant, spec.trial_id)
        if key in specs:
            raise ValueError("duplicate roster trial")
        specs[key] = spec
    if not specs:
        raise ValueError("nonempty independent trial roster required")
    observed: dict[tuple[str, str], bool | None] = {}
    for row in responses:
        if (not isinstance(row, TrialResponse) or not _id(row.participant)
                or not _id(row.trial_id) or (row.response is not None and type(row.response) is not bool)):
            raise ValueError("invalid trial response")
        key = (row.participant, row.trial_id)
        if key in observed or key not in specs:
            raise ValueError("duplicate or extra response")
        observed[key] = row.response
    if observed.keys() != specs.keys():
        raise ValueError("missing response rows; explicitly record omissions as None")

    cells: dict[str, dict[str, list[BinaryTrial]]] = {}
    for key in sorted(specs):
        spec = specs[key]
        cell = cells.setdefault(spec.participant, {reference: [], comparison: []})
        cell[spec.condition].append(BinaryTrial(spec.target, observed[key]))
    pairs = []
    balanced = True
    sparse = False
    boundary = False
    for participant, cell in sorted(cells.items()):
        a = signal_detection(cell[reference])
        b = signal_detection(cell[comparison])
        # Count assignments, not just observed responses. Matching all four
        # denominators prevents unequal half-cell shrinkage from masquerading
        # as a condition contrast. A missing class also fails this check.
        counts = [sum(t.target is target for t in cell[condition])
                  for condition in (reference, comparison) for target in (True, False)]
        matched = len(set(counts)) == 1 and counts[0] > 0
        balanced &= matched
        sparse |= min(counts) < 10  # conservative screening floor, not a power claim
        boundary |= any(min(s.hits, s.misses, s.false_alarms, s.correct_rejections) == 0 for s in (a, b))
        d = None if not matched or a.d_prime is None or b.d_prime is None else b.d_prime - a.d_prime
        c = None if not matched or a.criterion is None or b.criterion is None else b.criterion - a.criterion
        pairs.append(ParticipantPair(participant, a, b, d, c))

    def result(d=None, c=None, di=None, ci=None, decision="ABSTAIN", reason=""):
        return PairedResult(reference, comparison, tuple(pairs), d, c, di, ci, decision, reason,
                            d_prime_margin, criterion_margin, bootstrap, seed)

    if any(p.reference.omissions or p.comparison.omissions for p in pairs):
        return result(reason="omissions: paired complete-data rival comparison unavailable")
    if any(p.reference.d_prime is None or p.comparison.d_prime is None for p in pairs):
        return result(reason="a participant-condition lacks a valid target class")
    if not balanced:
        return result(reason="independent roster must balance both target classes across conditions within each participant; unequal correction denominators")
    ds = [p.d_prime_difference for p in pairs]
    cs = [p.criterion_difference for p in pairs]
    d, c = math.fsum(ds) / len(ds), math.fsum(cs) / len(cs)
    if len(pairs) < 5:
        return result(d, c, reason="at least five independent participant pairs required for intervals")
    if sparse:
        return result(d, c, reason="sparse roster: at least 10 assigned trials per participant-condition-class required")
    if boundary:
        return result(d, c, reason="boundary response rates: zero observed SDT cell; rival decision unavailable")
    rng = random.Random(seed)
    dd, cc = [], []
    for _ in range(bootstrap):
        indices = rng.choices(range(len(pairs)), k=len(pairs))
        dd.append(math.fsum(ds[i] for i in indices) / len(indices))
        cc.append(math.fsum(cs[i] for i in indices) / len(indices))
    dd.sort()
    cc.sort()
    di = (_quantile(dd, .0125), _quantile(dd, .9875))
    ci = (_quantile(cc, .0125), _quantile(cc, .9875))
    if any(math.isclose(lo, hi, rel_tol=1e-12, abs_tol=1e-12) for lo, hi in (di, ci)):
        return result(d, c, reason="degenerate participant bootstrap: zero-width endpoint interval cannot establish equivalence or difference")
    dr, cr = _region(di, d_prime_margin), _region(ci, criterion_margin)
    decision = {("different", "equivalent"): "SENSITIVITY_ONLY",
                ("equivalent", "different"): "CRITERION_ONLY",
                ("different", "different"): "BOTH_DIFFER",
                ("equivalent", "equivalent"): "PRACTICAL_TIE"}.get((dr, cr), "ABSTAIN")
    return result(d, c, di, ci, decision, f"sensitivity={dr}; criterion={cr}; descriptive contrasts only")


def synthetic_example() -> tuple[list[TrialSpec], list[TrialResponse]]:
    """Balanced deterministic counts with a criterion shift and fixed d-prime."""
    roster, responses = [], []
    for participant in range(8):
        for condition, hits, alarms in (("reference", 75, 50), ("comparison", 50, 25)):
            for target, yes in ((True, hits), (False, alarms)):
                for i in range(100):
                    tid = f"{condition}-{int(target)}-{i}"
                    roster.append(TrialSpec(f"p{participant}", tid, condition, target))
                    responses.append(TrialResponse(f"p{participant}", tid, i < yes))
    return roster, responses


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--seed", type=int, default=0)
    args = parser.parse_args()
    roster, responses = synthetic_example()
    result = paired_sdt(roster, responses, reference="reference", comparison="comparison",
                        d_prime_margin=.1, criterion_margin=.1, seed=args.seed)
    print(json.dumps({"synthetic_only": True, **asdict(result)}, indent=2, allow_nan=False))


if __name__ == "__main__":
    main()
