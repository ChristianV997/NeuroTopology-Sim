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


# Per-endpoint tail probability for Bonferroni nominal 95% family coverage
# across two simultaneous contrasts (d-prime and criterion).
_BONFERRONI_TAIL = 0.0125
_BONFERRONI_UPPER_PROB = 1.0 - _BONFERRONI_TAIL


def _betacf(a: float, b: float, x: float) -> float:
    """Lentz continued fraction for the regularized incomplete beta function."""
    fpmin = 1e-300
    qab = a + b
    qap = a + 1.0
    qam = a - 1.0
    c = 1.0
    d = 1.0 - qab * x / qap
    if abs(d) < fpmin:
        d = fpmin
    d = 1.0 / d
    h = d
    for m in range(1, 201):
        m2 = 2 * m
        aa = m * (b - m) * x / ((qam + m2) * (a + m2))
        d = 1.0 + aa * d
        if abs(d) < fpmin:
            d = fpmin
        c = 1.0 + aa / c
        if abs(c) < fpmin:
            c = fpmin
        d = 1.0 / d
        h *= d * c
        aa = -(a + m) * (qab + m) * x / ((a + m2) * (qap + m2))
        d = 1.0 + aa * d
        if abs(d) < fpmin:
            d = fpmin
        c = 1.0 + aa / c
        if abs(c) < fpmin:
            c = fpmin
        d = 1.0 / d
        delta = d * c
        h *= delta
        if abs(delta - 1.0) <= 1e-15:
            return h
    raise RuntimeError("incomplete beta continued fraction did not converge")


def _betainc(a: float, b: float, x: float) -> float:
    """Regularized incomplete beta function I_x(a, b) for 0 <= x <= 1."""
    if x <= 0.0:
        return 0.0
    if x >= 1.0:
        return 1.0
    bt = math.exp(
        math.lgamma(a + b) - math.lgamma(a) - math.lgamma(b)
        + a * math.log(x) + b * math.log1p(-x)
    )
    if x < (a + 1.0) / (a + b + 2.0):
        return bt * _betacf(a, b, x) / a
    return 1.0 - bt * _betacf(b, a, 1.0 - x) / b


def _student_t_critical(df: int, upper_prob: float = _BONFERRONI_UPPER_PROB) -> float:
    """Exact two-sided/upper Student-t quantile using pure stdlib.

    Solves I_u(0.5, df / 2) = 2 * upper_prob - 1 with u = t^2 / (df + t^2),
    preserving relative precision for both small and large degrees of freedom.
    """
    if type(df) is not int or df < 1:
        raise ValueError("df must be a positive integer")
    if not (0.0 < upper_prob < 1.0) or not math.isfinite(upper_prob):
        raise ValueError("upper_prob must be strictly between 0 and 1")
    if upper_prob == 0.5:
        return 0.0
    if upper_prob < 0.5:
        return -_student_t_critical(df, 1.0 - upper_prob)
    target = 2.0 * upper_prob - 1.0
    half_df = df / 2.0
    lo, hi = 0.0, 1.0
    for _ in range(120):
        mid = 0.5 * (lo + hi)
        if _betainc(0.5, half_df, mid) < target:
            lo = mid
        else:
            hi = mid
        if hi - lo <= 1e-15 * max(hi, 1e-300):
            break
    u = 0.5 * (lo + hi)
    return math.sqrt(df * u / (1.0 - u))


def _student_t_interval(values: list[float], upper_prob: float = _BONFERRONI_UPPER_PROB) -> tuple[float, float]:
    """Equal-weight paired Student-t interval for the mean of participant differences."""
    n = len(values)
    if n < 2:
        raise ValueError("at least two participant pairs required for Student-t interval")
    mean = math.fsum(values) / n
    ss = math.fsum((x - mean) ** 2 for x in values)
    se = math.sqrt(ss / (n - 1) / n)
    half_width = _student_t_critical(n - 1, upper_prob) * se
    return (mean - half_width, mean + half_width)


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
    boundary rates and degenerate intervals prevent a rival decision.
    Each endpoint interval is the conservative outer envelope of the
    whole-pair percentile bootstrap and the exact paired Student-t interval
    (Bonferroni 1.25% / 98.75% tails), preventing under-coverage at small N.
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
    boot_di = (_quantile(dd, _BONFERRONI_TAIL), _quantile(dd, _BONFERRONI_UPPER_PROB))
    boot_ci = (_quantile(cc, _BONFERRONI_TAIL), _quantile(cc, _BONFERRONI_UPPER_PROB))
    t_di = _student_t_interval(ds, _BONFERRONI_UPPER_PROB)
    t_ci = _student_t_interval(cs, _BONFERRONI_UPPER_PROB)
    di = (min(boot_di[0], t_di[0]), max(boot_di[1], t_di[1]))
    ci = (min(boot_ci[0], t_ci[0]), max(boot_ci[1], t_ci[1]))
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
