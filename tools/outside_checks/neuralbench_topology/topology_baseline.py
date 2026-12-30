"""NeuralBench's covariance baseline with the repository's topology features added.

``CovTsLR`` is NeuralBench's own baseline. ``TopologyCovTsLR`` keeps its
covariance pipeline unchanged and appends the H0/H1 persistence summaries from
``tools.neurotech_benchmark.topology_increment.topology_features``, so any
difference between the two comes from those columns.
"""
from __future__ import annotations

import functools
import typing as tp

import numpy as np
from sklearn.base import BaseEstimator, TransformerMixin
from sklearn.pipeline import make_pipeline, make_union
from sklearn.preprocessing import StandardScaler

from neuralbench.baselines import CovTsLR

from tools.neurotech_benchmark.topology_increment import topology_features
from tools.outside_checks.neuralbench_topology.plain_checks import donated_rows


@functools.lru_cache(maxsize=4)
def _load_table(path: str) -> dict:
    with np.load(path) as stored:
        return dict(zip(stored["keys"].tolist(), stored["rows"]))


class TopologyColumns(TransformerMixin, BaseEstimator):
    """One row of topology features per trial, or for the control another trial's row."""

    def __init__(self, donors: str | None = None):
        self.donors = donors

    def fit(self, X, y=None):
        return self

    def transform(self, X):
        if self.donors:  # the control: rows fixed beforehand by ``plain_checks.donor_table``
            return donated_rows(_load_table(self.donors), X)
        return topology_features(X)


class TopologyCovTsLR(CovTsLR):
    """``CovTsLR`` plus topology columns. ``donor_rows`` (a file path) makes it the control."""

    donor_rows: str | None = None

    def _build_pipeline(self, **kwargs: tp.Any):
        baseline = super()._build_pipeline(**kwargs)
        *covariance_steps, scaler, head = [step for _, step in baseline.steps]
        return make_pipeline(
            make_union(
                make_pipeline(*covariance_steps),
                TopologyColumns(donors=self.donor_rows),
            ),
            StandardScaler(),
            head,
        )
