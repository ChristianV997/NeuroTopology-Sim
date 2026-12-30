"""Synthetic, distance-only SPD geometry audit; no dataset or model fitting."""

from .geometry import DistanceResult, compare_distances, synthetic_report

__all__ = ["DistanceResult", "compare_distances", "synthetic_report"]
