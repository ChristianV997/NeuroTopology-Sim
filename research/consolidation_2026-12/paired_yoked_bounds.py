"""Conservative pair-randomization bounds for a fixed yoked study population.

Each independent fair coin assigns controller/replay roles within one pair.
Potential outcomes include both members' role assignment and the yoking regime.
Inputs are per-pair intervals for the observed role-specific scores, with missing
values already bounded. This is not a model for forming pairs or proving safety.
"""
from math import isfinite, log, sqrt, inf
from statistics import NormalDist


def interval(x, low, high):
    if (len(x) != 2 or not all(isfinite(v) for v in x)
            or not low <= x[0] <= x[1] <= high):
        raise ValueError("invalid bounded interval")
    return tuple(x)


def pair_difference_bounds(role1, role0, score_low, score_high, alpha=.05):
    """One-sided lower and upper bounds separately, each at level 1-alpha.

    Scores are in [score_low,score_high]. Roles may interfere within a pair;
    pairs' assignments must be independent and there must be no cross-pair
    interference. Target is the average of the two members' role contrasts
    under the specified yoking regime, not an isolated treatment effect.
    """
    if (not role1 or len(role1) != len(role0) or not 0 < alpha < 1
            or not isfinite(score_low) or not isfinite(score_high)
            or score_low >= score_high):
        raise ValueError("paired nonempty scores and valid bounds required")
    a = [interval(x, score_low, score_high) for x in role1]
    b = [interval(x, score_low, score_high) for x in role0]
    n = len(a)
    lo = sum(x[0]-y[1] for x,y in zip(a,b))/n
    hi = sum(x[1]-y[0] for x,y in zip(a,b))/n
    # Difference lies in [low-high, high-low], width 2*(high-low).
    pad = 2*(score_high-score_low)*sqrt(log(1/alpha)/(2*n))
    return max(score_low-score_high, lo-pad), min(score_high-score_low, hi+pad)


def paired_dprime_lower(role1, role0, alpha=.05):
    """Lower bound for marginal d-prime difference; rows are (H interval,F interval).

    Conditional on specified trial counts/measurement model. Uses a union
    bound over eight one-sided tails for four marginal rates. It is not mean
    individual d-prime; unknown missing responses must already be bounded.
    """
    if not role1 or len(role1) != len(role0) or not 0 < alpha < 1:
        raise ValueError("paired nonempty rates and valid alpha required")
    n = len(role1)
    pad = sqrt(log(8/alpha)/(2*n))

    def rate_bounds(rows):
        if any(len(row) != 2 for row in rows):
            raise ValueError("hit and false-alarm intervals required")
        out = []
        for col in range(2):
            vals = [interval(row[col], 0, 1) for row in rows]
            out.append((max(0., sum(v[0] for v in vals)/n-pad),
                        min(1., sum(v[1] for v in vals)/n+pad)))
        return out

    (h1, _), (_, f1) = rate_bounds(role1)
    (_, h0), (f0, _) = rate_bounds(role0)
    # Endpoint ambiguity is inconclusive, not a continuity correction.
    if not all(0 < p < 1 for p in (h1, f1, h0, f0)):
        return -inf
    z = NormalDist().inv_cdf
    return z(h1)-z(f1)-z(h0)+z(f0)
