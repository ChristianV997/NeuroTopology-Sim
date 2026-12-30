"""Descriptive task estimators. No clinical or latent-state interpretation."""
from __future__ import annotations

from dataclasses import dataclass
from math import isfinite
from statistics import NormalDist
from typing import Iterable, Optional


@dataclass(frozen=True)
class BinaryTrial:
    target: bool
    response: Optional[bool]


def _binary(value: object) -> bool:
    return type(value) is bool


@dataclass(frozen=True)
class SDT:
    hits: int
    misses: int
    false_alarms: int
    correct_rejections: int
    omissions: int
    invalid: int
    d_prime: Optional[float]
    criterion: Optional[float]
    correction: str


def signal_detection(trials: Iterable[BinaryTrial], *, correction: str = "loglinear") -> SDT:
    """Equal-variance yes/no SDT among valid responses; retain missing counts.

    Invalid targets are rejected. Responses other than bool or None are invalid.
    Both target classes need at least one valid response. Correction is applied
    to both rates, including non-extreme rates, when loglinear is selected.
    """
    if correction not in ("loglinear", "none"):
        raise ValueError("correction must be loglinear or none")
    h = m = f = r = missing = invalid = 0
    for trial in trials:
        if not _binary(trial.target):
            raise ValueError("target must be bool")
        if trial.response is None:
            missing += 1
        elif not _binary(trial.response):
            invalid += 1
        elif trial.target:
            if trial.response:
                h += 1
            else:
                m += 1
        elif trial.response:
            f += 1
        else:
            r += 1
    d = c = None
    if h + m and f + r:
        hp = (h + .5) / (h + m + 1) if correction == "loglinear" else h / (h + m)
        fp = (f + .5) / (f + r + 1) if correction == "loglinear" else f / (f + r)
        if 0 < hp < 1 and 0 < fp < 1:
            zh, zf = NormalDist().inv_cdf(hp), NormalDist().inv_cdf(fp)
            d, c = zh - zf, -(zh + zf) / 2
    return SDT(h, m, f, r, missing, invalid, d, c, correction)


@dataclass(frozen=True)
class Confidence:
    paired: int
    missing: int
    invalid: int
    brier: Optional[float]
    mean_confidence: Optional[float]
    accuracy: Optional[float]
    type2_auc: Optional[float]


def confidence_summary(observations: Iterable[tuple[bool, Optional[float]]]) -> Confidence:
    """Probability-of-correctness Brier score and type-2 AUC (ties half).

    AUC is descriptive discrimination, not meta-d-prime. Confidence must be
    elicited as probability of being correct in [0,1].
    """
    pairs = []
    missing = invalid = 0
    for correct, confidence in observations:
        if not _binary(correct):
            raise ValueError("correct must be bool")
        if confidence is None:
            missing += 1
        elif (type(confidence) not in (float, int)
              or (type(confidence) is float and not isfinite(confidence))
              or not 0 <= confidence <= 1):
            invalid += 1
        else:
            pairs.append((correct, float(confidence)))
    if not pairs:
        return Confidence(0, missing, invalid, None, None, None, None)
    good = [v for y, v in pairs if y]
    bad = [v for y, v in pairs if not y]
    # Sorted ranks avoid quadratic storage and account for ties.
    from bisect import bisect_left, bisect_right
    bad.sort()
    auc = (sum((bisect_left(bad, v) + bisect_right(bad, v)) / 2 for v in good)
           / (len(good) * len(bad))) if good and bad else None
    n = len(pairs)
    return Confidence(n, missing, invalid, sum((v - y) ** 2 for y, v in pairs) / n,
                      sum(v for _, v in pairs) / n, len(good) / n, auc)


@dataclass(frozen=True)
class ReportArm:
    assigned: int
    observed: int
    missing: int
    mean: Optional[float]
    bounds: Optional[tuple[float, float]]


def _arm(values: Iterable[Optional[float]]) -> ReportArm:
    n = k = 0
    total = 0.0
    for value in values:
        n += 1
        if value is None:
            continue
        if (type(value) not in (float, int, bool)
                or (type(value) is float and not isfinite(value))
                or not 0 <= value <= 1):
            raise ValueError("outcome must be in [0,1] or None")
        k += 1
        total += value
    return ReportArm(n, k, n - k, total / k if k else None,
                     (total / n, (total + n - k) / n) if n else None)


@dataclass(frozen=True)
class ReportContrast:
    requested: ReportArm
    omitted: ReportArm
    complete_case_difference: Optional[float]
    assigned_difference_bounds: Optional[tuple[float, float]]


def report_contrast(requested: Iterable[Optional[float]],
                    omitted: Iterable[Optional[float]]) -> ReportContrast:
    """Difference on an outcome observed in both randomized request arms.

    Bounds assume a well-defined [0,1] outcome for every assigned unit. They
    are identification bounds, not confidence intervals or a causal proof.
    """
    a, b = _arm(requested), _arm(omitted)
    diff = a.mean - b.mean if a.mean is not None and b.mean is not None else None
    bounds = (a.bounds[0] - b.bounds[1], a.bounds[1] - b.bounds[0]) if a.bounds and b.bounds else None
    return ReportContrast(a, b, diff, bounds)
