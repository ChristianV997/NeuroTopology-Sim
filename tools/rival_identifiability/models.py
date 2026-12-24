"""Restricted action models. Scores are in logit units, not biological states."""
from __future__ import annotations

import math
from collections.abc import Sequence
from fractions import Fraction


def _validate_tolerance(tolerance: int | float) -> int | float:
    """Validate a finite, nonnegative tolerance without leaking overflow."""
    if isinstance(tolerance, bool) or not isinstance(tolerance, (int, float)):
        raise ValueError("tolerance must be a finite nonnegative int or float")
    if tolerance < 0:
        raise ValueError("tolerance must be nonnegative")
    try:
        finite = math.isfinite(float(tolerance))
    except OverflowError as exc:
        raise ValueError("tolerance must be representable as a finite float") from exc
    if not finite:
        raise ValueError("tolerance must be finite")
    return tolerance


def softmax(scores: Sequence[float]) -> tuple[float, ...]:
    """Stable softmax over a nonempty finite action vector."""
    if not scores or not all(math.isfinite(x) for x in scores):
        raise ValueError("scores must be nonempty and finite")
    peak = max(scores)
    weights = [math.exp(x - peak) for x in scores]
    total = sum(weights)
    return tuple(x / total for x in weights)


def equivalent_logits(a: Sequence[float], b: Sequence[float],
                      tolerance: float = 1e-10) -> bool:
    """Test equality up to a common offset with an int/float tolerance.

    Finite floats and integers with finite float representations are supported;
    booleans, nonfinite floats, and overflowing integers are rejected.
    """
    if not a or len(a) != len(b):
        raise ValueError(
            "matching nonempty vectors and a numeric nonnegative tolerance required"
        )
    tolerance = _validate_tolerance(tolerance)
    if not all(math.isfinite(x) for x in (*a, *b)):
        raise ValueError("finite logits required")
    if tuple(a) == tuple(b):
        return True
    # Exact rational representations avoid overflow and cancellation when
    # finite float logits span both signs near the representable limit.
    offset = Fraction(b[0]) - Fraction(a[0])
    tol = Fraction(tolerance)
    return all(abs((Fraction(y) - Fraction(x)) - offset) <= tol
               for x, y in zip(a, b))


def _validate_features(value: Sequence[float], information: Sequence[float], *,
                       model: str, beta: float, weight: float, offset: float = 0.0) -> None:
    if len(value) != len(information) or not value:
        raise ValueError("features must have matching nonempty action support")
    if model not in {"ai", "information_rl", "reward_rl"}:
        raise ValueError("unknown model")
    try:
        finite = all(math.isfinite(x) for x in (*value, *information, beta, weight, offset))
    except (TypeError, OverflowError) as exc:
        raise ValueError("finite inputs required") from exc
    if not finite:
        raise ValueError("finite inputs required")
    if beta <= 0 or weight < 0:
        raise ValueError("positive beta and nonnegative weight required")


def _exact_contrasts(value: Sequence[float], information: Sequence[float], *,
                     model: str, beta: float, weight: float) -> tuple[Fraction, ...]:
    """Exact action-zero contrasts of the supplied finite numeric inputs.

    Subtracting features separately can lose a small contrast when large value
    and information terms cancel. Rationals also avoid intermediate overflow.
    """
    _validate_features(value, information, model=model, beta=beta, weight=weight)
    b = Fraction(beta)
    w = Fraction(0 if model == "reward_rl" else weight)
    base = Fraction(value[0]) + w * Fraction(information[0])
    return tuple(b * (Fraction(v) + w * Fraction(i) - base)
                 for v, i in zip(value, information))


def binary_logit(value: Sequence[float], information: Sequence[float], *,
                 model: str, beta: float = 1.0, weight: float = 0.0) -> float:
    """Action 1 minus action 0 logit, cancelling common offsets first."""
    if len(value) != 2:
        raise ValueError("binary action support required")
    contrast = _exact_contrasts(value, information, model=model, beta=beta, weight=weight)[1]
    try:
        z = float(contrast)
    except OverflowError as exc:
        raise ValueError("finite binary logit required") from exc
    if not math.isfinite(z):
        raise ValueError("finite binary logit required")
    return z


def binary_log_probability(logit: float, choice: int, lapse: float = 0.0) -> float:
    """Log probability of a binary choice, including uniform lapse mixing.

    Work with the signed logit directly: subtracting a rounded probability
    from one loses rare choices even at logits such as +100.
    """
    if type(choice) is not int or choice not in (0, 1):
        raise ValueError("binary choice must be 0 or 1")
    if not math.isfinite(logit) or not math.isfinite(lapse) or not 0 <= lapse < 1:
        raise ValueError("finite logit and lapse in [0, 1) required")
    signed = logit if choice == 1 else -logit
    log_p = -max(-signed, 0.0) - math.log1p(math.exp(-abs(signed)))
    if lapse == 0:
        return log_p
    a = math.log1p(-lapse) + log_p
    b = math.log(lapse) - math.log(2.0)
    peak, small = max(a, b), min(a, b)
    return peak + math.log1p(math.exp(small - peak))


def probabilities(value: Sequence[float], information: Sequence[float], *,
                  model: str, beta: float = 1.0, weight: float = 0.0,
                  offset: float = 0.0) -> tuple[float, ...]:
    """AI and information-bonus RL share the same specified information feature."""
    _validate_features(value, information, model=model, beta=beta, weight=weight, offset=offset)
    # A common additive offset cancels in softmax. Keep validation above,
    # but omit it here to avoid erasing differences at large finite magnitudes.
    contrasts = _exact_contrasts(value, information, model=model, beta=beta, weight=weight)
    peak = max(contrasts)
    # Below -746 the exponential rounds to zero in binary64. Avoid converting
    # an arbitrarily large exact difference to float before this check.
    weights = [0.0 if c - peak < -746 else math.exp(float(c - peak)) for c in contrasts]
    total = sum(weights)
    return tuple(w / total for w in weights)
