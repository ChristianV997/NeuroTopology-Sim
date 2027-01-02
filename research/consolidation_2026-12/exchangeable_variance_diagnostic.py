"""Exact exchangeable-average variance identity for finite rational moments."""
from fractions import Fraction as F


def average_variance(n, marginal_variance, pair_covariance):
    if type(n) is not int or n < 2:
        raise ValueError("at least two exchangeable observations required")
    v, c = F(marginal_variance), F(pair_covariance)
    if v < 0 or c > v or c < -v/(n-1):
        raise ValueError("inconsistent exchangeable covariance")
    return (v + (n-1)*c)/n
