"""Known-swirl checks for callers that turn a real signal into swirl counts.

``compute_Qz`` takes a complex field and reads its angle. Handing it phase
angles turns every value into 0 or pi, and a phase taken from a signal's size
``|psi|`` can never wind.
"""
from __future__ import annotations

import importlib.util
import json
import sys
import types
from pathlib import Path

import numpy as np
import pytest

pytest.importorskip("scipy")

SIDE = 32
TIMEPOINTS = 40
CYCLES = 3


def _known_swirl(timepoints: int = TIMEPOINTS) -> np.ndarray:
    """(SIDE, SIDE, timepoints) oscillation whose phase holds exactly one swirl.

    Whole cycles, so the Hilbert phase of the real signal is exactly
    ``swirl + 2*pi*CYCLES*t/timepoints`` and every frame holds one swirl.
    """
    x, y = np.meshgrid(np.linspace(-1, 1, SIDE), np.linspace(-1, 1, SIDE), indexing="ij")
    step = 2 * np.pi * CYCLES * np.arange(timepoints) / timepoints
    return np.cos(np.arctan2(y, x)[:, :, None] + step[None, None, :])


def _load_script(name: str):
    path = Path(__file__).resolve().parents[1] / "scripts" / f"{name}.py"
    spec = importlib.util.spec_from_file_location(f"_swirl_{name}", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_fast_tr_mode_counts_one_known_swirl(tmp_path, monkeypatch):
    import pipelines.run_fast_tr_validation as pipeline

    swirl = _known_swirl().astype(complex)
    monkeypatch.setattr(pipeline, "_generate_synthetic_fast_tr_bold", lambda *args: swirl)

    record = pipeline.run(tmp_path / "record.json", n_voxels=SIDE, n_timepoints=TIMEPOINTS)

    # abs(): the sign convention belongs to core.topology.
    assert abs(record.metrics["q_mean"]) == pytest.approx(1.0)
    assert record.metrics["qabs_mean"] == pytest.approx(1.0)
    assert record.input["phase_source"] == "real_part_mean_removed"


def test_nki_deployment_script_counts_one_known_swirl(tmp_path, monkeypatch):
    script = _load_script("deploy_nki_rs")
    # The script reads the middle slice of an (x, y, z, t) image.
    image = types.SimpleNamespace(get_fdata=lambda: np.repeat(_known_swirl()[:, :, None, :], 2, axis=2))
    monkeypatch.setitem(sys.modules, "nibabel", types.SimpleNamespace(load=lambda path: image))
    fetcher = types.SimpleNamespace(fetch_subject=lambda subject, session: "made-up.nii.gz")
    monkeypatch.setitem(sys.modules, "validation.s3_fetchers",
                        types.SimpleNamespace(NKIRSFetcher=lambda cache_dir: fetcher))
    # The fetcher is only built when boto3 imports; the local cache covers the other case.
    (tmp_path / "sub-X_ses-01_task-rest_bold.nii.gz").touch()

    script.deploy_nki_rs(str(tmp_path), str(tmp_path / "out"), sample_subjects=["X"])

    (row,) = json.loads((tmp_path / "out" / "fast_tr_phase_topology_metrics.json").read_text())
    assert abs(row["q_mean"]) == pytest.approx(1.0)
    assert row["qabs_mean"] == pytest.approx(1.0)


def test_synthetic_deployment_script_counts_one_known_swirl(monkeypatch):
    script = _load_script("test_deployment_synthetic")
    # The script draws a real and then an imaginary part; both get the swirl.
    swirl = _known_swirl(500)
    monkeypatch.setattr(script.np.random, "randn", lambda *shape: swirl)

    result = script.test_deploy_nki_rs_synthetic()

    assert abs(result["q_mean"]) == pytest.approx(1.0)
    assert result["qabs_mean"] == pytest.approx(1.0)
