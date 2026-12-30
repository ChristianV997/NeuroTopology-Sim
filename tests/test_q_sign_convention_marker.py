"""Files holding signed winding values name their sign convention.

Older files have no marker, and their signed values may point the other way.
"""
from __future__ import annotations

import json

import numpy as np
import pytest

from core.topology import Q_SIGN_CONVENTION, compute_Q_slice
from validation.synthetic import single_vortex


def _read(path):
    return json.loads(path.read_text(encoding="utf-8"))


def test_marker_names_what_the_count_does():
    y, x = np.mgrid[:8, :8] - 3.4
    assert Q_SIGN_CONVENTION == "counter_clockwise_positive"
    assert compute_Q_slice(np.arctan2(y, x)) == 1


def test_qzt_and_physics_meta(tmp_path):
    from pipelines.run_physics import run_from_npy
    from pipelines.run_qzt import run as run_qzt

    (tmp_path / "in").mkdir()
    np.save(tmp_path / "in" / "psi.npy", single_vortex(N=8))
    run_qzt(tmp_path / "in", tmp_path / "qzt")
    assert _read(tmp_path / "qzt" / "evidence_meta.json")["q_sign_convention"] == Q_SIGN_CONVENTION

    yy, xx = np.mgrid[0:8, 0:8].astype(float)
    np.save(tmp_path / "sample.npy", np.stack([xx, yy], axis=-1))
    run_from_npy(tmp_path / "sample.npy", tmp_path / "well.csv")
    assert _read(tmp_path / "well.csv.meta.json")["q_sign_convention"] == Q_SIGN_CONVENTION


def test_hypothesis_summary(tmp_path):
    from pathlib import Path

    from pipelines.hypothesis import run

    spec = Path(__file__).resolve().parents[1] / "governance" / "specs" / "HYP-20260507-001.yaml"
    run(spec, tmp_path)
    assert _read(tmp_path / "summary.json")["q_sign_convention"] == Q_SIGN_CONVENTION


def test_montage_report():
    from sciencer_d.btc_icft.level_t.spatial_topology import build_spatial_topology_report

    assert build_spatial_topology_report([], [])["q_sign_convention"] == Q_SIGN_CONVENTION


def test_fast_tr_record(tmp_path):
    from pipelines import run_fast_tr_validation as fast_tr

    fast_tr.run(output_csv=tmp_path / "record.json", n_voxels=8, n_timepoints=20)
    assert _read(tmp_path / "record.json")["metrics"]["q_sign_convention"] == Q_SIGN_CONVENTION


def test_stream_condition_summary():
    pytest.importorskip("scipy")
    from tools.stream_pitnn_cohort_ds005620 import _condition_summary

    assert _condition_summary([])["q_sign_convention"] == Q_SIGN_CONVENTION
