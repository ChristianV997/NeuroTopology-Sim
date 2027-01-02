"""Exact two-dimensional covariance-shift example; not a neural estimator."""
from fractions import Fraction as F
from tools.measurement_mixing_probe import matmul, inverse2


def transpose(a):
    return [list(row) for row in zip(*a)]


def covariance(m, d):
    return matmul(matmul(m, d), transpose(m))


def diagonal(a, b):
    return [[F(a), 0], [0, F(b)]]


def example():
    # Independent, unit-variance latent coordinates in the baseline.
    m = [[1, 2], [0, 1]]
    s0 = covariance(m, diagonal(1, 1))
    s1 = covariance(m, diagonal(1, 4))
    operator = matmul(s1, inverse2(s0))
    # Each column of M is an eigenvector of S1 S0^-1.
    lhs = matmul(operator, m)
    rhs = matmul(m, diagonal(1, 4))
    # A rational orthogonal rotation leaves isotropic covariances unchanged.
    rotation = [[F(3,5), F(-4,5)], [F(4,5), F(3,5)]]
    rotated = matmul(m, rotation)
    # An environment-specific sensor gain exactly mimics the latent variance
    # change. This is not distinguishable from the two covariances alone.
    drifting_m = matmul(m, diagonal(1, 2))
    drift_only = covariance(drifting_m, diagonal(1, 1))
    return dict(baseline=s0, shifted=s1, operator=operator,
                eigensystem_matches=lhs == rhs,
                sensor_drift_covariance=drift_only,
                drift_matches_latent_shift=drift_only == s1,
                isotropic_shift=covariance(m, diagonal(3,3)),
                rotated_isotropic_shift=covariance(rotated, diagonal(3,3)),
                rotated_distinct_shift=covariance(rotated, diagonal(1,4)))


if __name__ == "__main__":
    import json
    print(json.dumps(example(), default=str, indent=2))
