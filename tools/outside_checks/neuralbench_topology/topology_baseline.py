"""NeuralBench's covariance baseline with the repository's topology features added.

``CovTsLR`` is NeuralBench's own baseline. ``TopologyCovTsLR`` keeps its
covariance pipeline unchanged and appends the H0/H1 persistence summaries from
``tools.neurotech_benchmark.topology_increment.topology_features``, so any
difference between the two comes from those columns.
"""
from __future__ import annotations

import typing as tp

from sklearn.base import BaseEstimator, TransformerMixin
from sklearn.pipeline import make_pipeline, make_union
from sklearn.preprocessing import StandardScaler

from neuralbench.baselines import CovTsLR

from tools.neurotech_benchmark.topology_increment import topology_features
from tools.outside_checks.neuralbench_topology.plain_checks import deal_to_wrong_trials


class TopologyColumns(TransformerMixin, BaseEstimator):
    """One row of topology features per trial; optionally dealt to the wrong trials."""

    def __init__(self, shuffle: bool = False, seed: int = 0):
        self.shuffle = shuffle
        self.seed = seed

    def fit(self, X, y=None):
        return self

    def transform(self, X):
        rows = topology_features(X)
        if self.shuffle:  # the control: same values, no link to the trial
            rows = deal_to_wrong_trials(rows, self.seed)
        return rows


class TopologyCovTsLR(CovTsLR):
    """``CovTsLR`` plus topology columns. ``shuffle_topology`` is the control."""

    shuffle_topology: bool = False

    def _build_pipeline(self, **kwargs: tp.Any):
        baseline = super()._build_pipeline(**kwargs)
        *covariance_steps, scaler, head = [step for _, step in baseline.steps]
        return make_pipeline(
            make_union(
                make_pipeline(*covariance_steps),
                TopologyColumns(shuffle=self.shuffle_topology),
            ),
            StandardScaler(),
            head,
        )
