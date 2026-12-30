"""Neurolib evidence stamps and swirl counting — no neurolib install required."""
from __future__ import annotations

import sys
import types

import numpy as np
import pytest

from pipelines.run_neurolib import _grid_swirl_counts, neurolib_evidence_watermarks, run


def test_neurolib_watermarks_are_non_empirical():
    marks = neurolib_evidence_watermarks()
    assert marks["metrics_are_empirical"] is False
    assert marks["scientific_pass"] is False
    assert marks["run_mode"] == "synthetic"
    assert "synthetic" in marks["evidence_class"]
    assert marks["metric_kind"] == "neural_mass_topology"


def test_neurolib_watermarks_survive_run_record_make():
    from runs.run_record import RunRecordV1

    marks = neurolib_evidence_watermarks()
    record = RunRecordV1.make(
        run_id="abcd1234abcd1234",
        run_kind="neural_mass",
        data_mode="synthetic",
        metrics={"Q_mean": 0.0},
        **marks,
    )
    payload = record.to_dict()
    assert payload["evidence_class"] == marks["evidence_class"]
    assert payload["run_mode"] == "synthetic"
    assert payload["metrics_are_empirical"] is False
    assert payload["scientific_pass"] is False
    assert payload["metric_kind"] == "neural_mass_topology"


def _known_swirl(n_side: int = 6) -> np.ndarray:
    """Phases of one swirl on an n_side x n_side grid, listed row by row."""
    x, y = np.meshgrid(np.linspace(-1, 1, n_side), np.linspace(-1, 1, n_side), indexing="ij")
    return np.arctan2(y, x).reshape(-1, 1)


def test_grid_counts_read_one_known_swirl_as_one():
    """Regression: real angles were passed where compute_Qz expects a complex field."""
    qz, qabs, squares = _grid_swirl_counts(_known_swirl())

    # abs(): the sign convention belongs to core.topology, not to this pipeline.
    assert abs(int(qz[0])) == 1
    assert qabs[0] == pytest.approx(1.0)
    assert squares == 25


@pytest.mark.parametrize("n_nodes, squares", [(4, 1), (6, 2), (8, 3), (32, 21), (36, 25)])
def test_grid_counts_use_only_squares_made_of_real_regions(n_nodes, squares):
    qz, qabs, counted = _grid_swirl_counts(np.full((n_nodes, 3), 2.0))

    # Identical phases hold no swirl; padding the grid with phase 0 used to add some.
    assert counted == squares
    assert not qz.any()
    assert not qabs.any()


def test_run_labels_the_wiring_and_layout_as_not_anatomical(tmp_path, monkeypatch):
    pytest.importorskip("scipy")
    # The Kuramoto path only checks that neurolib is importable.
    monkeypatch.setitem(sys.modules, "neurolib", types.ModuleType("neurolib"))

    record = run(tmp_path / "record.json", n_nodes=8, t_max=1.0, seed=42)

    assert record.metrics["wiring"] == "random_symmetric"
    assert record.metrics["layout"] == "list_order_square_grid"
    assert record.metrics["layout_is_anatomical"] is False
    assert record.metrics["counted_squares"] == 3
    assert record.input["layout"] == "list_order_square_grid"


def test_run_refuses_too_few_regions_for_one_square(tmp_path):
    with pytest.raises(ValueError, match="at least 4"):
        run(tmp_path / "record.json", n_nodes=3)
