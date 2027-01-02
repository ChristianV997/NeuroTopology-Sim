"""Exact binary measurement aliases across populations and conditions.

Latent event prevalence is a task-specific hypothetical quantity, not an
awareness score. Sensitivity/false-positive rate require external calibration.
"""
from fractions import Fraction as F


def prob(x):
    x = F(str(x)) if type(x) is float else F(x)
    if not 0 <= x <= 1:
        raise ValueError("probability outside [0,1]")
    return x


def observed_rate(prevalence, sensitivity, false_positive):
    p, s, f = map(prob, (prevalence, sensitivity, false_positive))
    return s*p + f*(1-p)


def recover_rate(observed, sensitivity, false_positive):
    r, s, f = map(prob, (observed, sensitivity, false_positive))
    if s == f:
        raise ValueError("uninformative measurement; prevalence not identified")
    p = (r-f)/(s-f)
    if not 0 <= p <= 1:
        raise ValueError("observations incompatible with calibration")
    return p


def sign_reversal():
    # The event is less frequent in treatment, but reporting becomes easier.
    p0, p1 = F(1,2), F(2,5)
    r0 = observed_rate(p0, F(3,5), F(1,10))
    r1 = observed_rate(p1, F(9,10), F(1,5))
    return {"latent_difference": p1-p0, "reported_difference": r1-r0,
            "rates": (r0, r1)}


if __name__ == "__main__":
    print(sign_reversal())
