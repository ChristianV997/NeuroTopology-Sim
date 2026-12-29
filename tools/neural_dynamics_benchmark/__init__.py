"""Synthetic benchmark: are candidate neural-dynamics generators distinguishable after a common
observation pipeline and held-out perturbations?

Synthetic fixtures only. Every output is sensor-space and synthetic; nothing here is empirical,
clinical, or evidence about any biological system. See ``benchmark.py`` for what the benchmark
does and does not establish.
"""
from __future__ import annotations

from .benchmark import BenchmarkConfig, run_benchmark

__all__ = ["BenchmarkConfig", "run_benchmark"]
