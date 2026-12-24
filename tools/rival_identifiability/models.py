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


def probabilities(value: Sequence[float], information: Sequence[float], *,
                  model: str, beta: float = 1.0, weight: float = 0.0,
                  offset: float = 0.0) -> tuple[float, ...]:
    """AI and information-bonus RL share the same specified information feature."""
    if len(value) != len(information) or not value:
        raise ValueError("features must have matching nonempty action support")
    if model not in {"ai", "information_rl", "reward_rl"}:
        raise ValueError("unknown model")
    if not all(math.isfinite(x) for x in (*value, *information, beta, weight, offset)):
        raise ValueError("finite inputs required")
    if beta <= 0 or weight < 0:
        raise ValueError("positive beta and nonnegative weight required")
    # A common additive offset cancels in softmax. Keep validation above,
    # but omit it here to avoid erasing differences at large finite magnitudes.
    return softmax([beta * (v + (weight * i if model != "reward_rl" else 0))
                    for v, i in zip(value, information)])
