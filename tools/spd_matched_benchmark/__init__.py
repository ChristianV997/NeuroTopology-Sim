"""Offline matched-split SPD comparisons; no empirical promotion."""

from .benchmark import compare_fold, compare_loso, synthetic_benchmark

__all__ = ["compare_fold", "compare_loso", "synthetic_benchmark"]
