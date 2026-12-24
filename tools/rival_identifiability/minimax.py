"""Finite-design grid diagnostics for restricted softmax policies.

Each side has its own nuisance parameters. Distance is the maximum total
variation over the supplied contexts. A sampled minimum is not a positive
lower bound on the continuous-parameter minimum.
"""
from __future__ import annotations

import math
from collections.abc import Sequence
from dataclasses import dataclass
from fractions import Fraction

from .models import probabilities


@dataclass(frozen=True)
class Policy:
    model: str
    beta: float
    weight: float
    lapse: float

    def __post_init__(self) -> None:
        if not math.isfinite(self.lapse) or not 0 <= self.lapse < 1:
            raise ValueError("lapse must be finite and in [0, 1)")
        probabilities((0.0,), (0.0,), model=self.model,
                      beta=self.beta, weight=self.weight)


@dataclass(frozen=True)
class MinimaxResult:
    grid_distance_estimate: float
    exact_zero_witness: tuple[Policy, Policy] | None


def same_policy(left: Policy, right: Policy) -> bool:
    """Sufficient global equivalence certificate for arbitrary features."""
    def coefficients(p: Policy) -> tuple[Fraction, Fraction, Fraction]:
        beta = Fraction(p.beta)
        weight = Fraction(0 if p.model == "reward_rl" else p.weight)
        return beta, beta * weight, Fraction(p.lapse)

    return coefficients(left) == coefficients(right)


Design = Sequence[tuple[Sequence[float], Sequence[float]]]


def _uniform(contrasts: tuple[tuple[Fraction, ...], ...]) -> bool:
    return all(all(c == 0 for c in row) for row in contrasts)


def observational_classes(design: Design, policies: Sequence[Policy]) -> tuple[tuple[int, ...], ...]:
    """Partition policy indices by exact contrast certificates on this design.

    Equal contrasts and lapse imply equal choice laws at every supplied
    context. Uniform policies are independent of lapse. Different lapses can
    sometimes produce the same nonuniform law: those cases are not certified
    here. This is not a partition of all possible theoretical models.
    """
    if not design or not policies:
        raise ValueError("nonempty design and policies required")
    groups: dict[tuple, list[int]] = {}
    for index, policy in enumerate(policies):
        contrasts = tuple(_contrasts(policy, v, i) for v, i in design)
        key = (contrasts, None if _uniform(contrasts) else Fraction(policy.lapse))
        groups.setdefault(key, []).append(index)
    return tuple(tuple(group) for group in groups.values())


def _contrasts(policy: Policy, value: Sequence[float],
               info: Sequence[float]) -> tuple[Fraction, ...]:
    """Exact logits relative to action zero, for the supplied numeric inputs."""
    if not value or len(value) != len(info):
        raise ValueError("matching nonempty action features required")
    if not all(math.isfinite(x) for x in (*value, *info)):
        raise ValueError("finite features required")
    beta = Fraction(policy.beta)
    weight = Fraction(0 if policy.model == "reward_rl" else policy.weight)
    base = Fraction(value[0]) + weight * Fraction(info[0])
    return tuple(beta * (Fraction(v) + weight * Fraction(i) - base)
                 for v, i in zip(value, info))


def minimax_separation(design: Design, left: Sequence[Policy],
                       right: Sequence[Policy]) -> MinimaxResult:
    """Estimate min over nuisance pairs of max context TV.

    An equal-lapse, equal-contrast witness gives zero on this design. Uniform
    policies also agree for different lapses, since the lapse is uniform.
    Otherwise the grid result is only a sampled diagnostic, not a certified
    continuous optimum or positive lower bound.
    """
    if not design or not left or not right:
        raise ValueError("nonempty design and nuisance grids required")

    def prepare(policy: Policy):
        contrasts = tuple(_contrasts(policy, v, i) for v, i in design)
        probs = tuple(tuple((1 - policy.lapse) * p + policy.lapse / len(ps)
                            for p in ps)
                      for v, i in design
                      for ps in [probabilities(v, i, model=policy.model,
                                               beta=policy.beta, weight=policy.weight)])
        return policy, contrasts, probs

    lhs = [prepare(p) for p in left]
    rhs = [prepare(p) for p in right]
    best = math.inf
    for a, ac, ap in lhs:
        for b, bc, bp in rhs:
            if ac == bc and (a.lapse == b.lapse or _uniform(ac)):
                return MinimaxResult(0.0, (a, b))
            distance = max(sum(abs(x - y) for x, y in zip(p, q)) / 2
                           for p, q in zip(ap, bp))
            best = min(best, distance)
    return MinimaxResult(best, None)
