"""Scalar formula for a synthetic qubit GAD channel; not EEG capacity."""
import math


def entropy(p):
    if not math.isfinite(p) or not 0 <= p <= 1:
        raise ValueError("probability outside [0,1]")
    return -sum(x * math.log(x) for x in (p, 1-p) if x > 0)


def objective(gamma, nu, p):
    if not all(math.isfinite(x) and 0 <= x <= 1 for x in (gamma, nu, p)):
        raise ValueError("parameters outside [0,1]")
    v = gamma * nu * (1-nu) + gamma * (1-gamma) * (p-nu)**2
    disc = max(0.0, 1-4*v)  # roundoff at the maximally mixed state
    return entropy((1-gamma)*p + gamma*nu) - entropy((1+math.sqrt(disc))/2)


def grid_bits(gamma, nu, steps=1000):
    """Grid lower bound on the analytic maximum, not a certified optimizer."""
    if type(steps) is not int or not 1 <= steps <= 100000:
        raise ValueError("invalid grid size")
    return max(objective(gamma, nu, i/steps) for i in range(steps+1))/math.log(2)
