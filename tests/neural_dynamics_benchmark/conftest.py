"""Shared small-config fixtures. Synthetic only: no data files, network, or API keys."""
from __future__ import annotations

import pytest

from tools.neural_dynamics_benchmark.benchmark import BenchmarkConfig, run_benchmark

SMALL = BenchmarkConfig(n_train_seeds=3, n_test_seeds=3, n_samples=300, n_permutations=100)


@pytest.fixture(scope="session")
def small_cfg() -> BenchmarkConfig:
    return SMALL


@pytest.fixture(scope="session")
def small_report(small_cfg):
    return run_benchmark(small_cfg)
