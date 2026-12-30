"""Synthetic only. The MNE test needs the neurotech profile."""
import importlib.util
import json
import os

import numpy as np
import pytest

from tools.neurotech_benchmark.reconstruction_topology import (
    analytic_band,
    audit_reconstruction,
    main,
    mne_spline_reconstruction,
    triangle_winding,
)

SFREQ = 100.0
TIME = np.arange(200) / SFREQ
NAMES = ["A", "B", "C", "D"]
XY = np.array([[0.0, 0.0], [1.0, 0.0], [0.0, 1.0], [-1.0, -1.0]])
MESH = [[0, 1, 2], [0, 3, 1]]


def _waves(*phases):
    return np.array([np.cos(2 * np.pi * 10 * TIME + p) for p in phases])


def _audit(measured, reconstructed, **kwargs):
    options = {"channel_names": NAMES, "positions": XY, "held_out": ["C"], "sfreq": SFREQ,
               "source": "synthetic", "triangles": MESH, **kwargs}
    return audit_reconstruction(measured, reconstructed, **options)


def test_defect_created_by_a_filled_channel_is_reported_as_introduced():
    measured = _waves(0.0, 2.2, 1.0, 0.5)
    audit = _audit(measured, _waves(0.0, 2.2, 4.3, 0.5))
    assert audit.winding.triangles_checked == 1
    assert audit.winding.measured_defects == 0
    assert audit.winding.introduced == audit.winding.samples > 0
    assert audit.channel_errors["C"].mean_abs_phase_error_rad == pytest.approx(2 * np.pi - 3.3)
    assert audit.retained_channel_rmse == 0 and audit.scientific_pass is False


def test_defect_erased_by_a_filled_channel_is_reported_as_lost():
    audit = _audit(_waves(0.0, 2.2, 4.3, 0.5), _waves(0.0, 2.2, 1.0, 0.5))
    assert audit.winding.lost == audit.winding.samples
    assert audit.winding.introduced == audit.winding.sign_flipped == 0


def test_exact_reconstruction_changes_nothing_and_orientation_is_normalized():
    measured = _waves(0.0, 2.2, 4.3, 0.5)
    audit = _audit(measured, measured, triangles=[[0, 2, 1], [0, 3, 1]])
    assert audit.winding.introduced == audit.winding.lost == 0
    assert audit.channel_errors["C"].rmse == 0
    assert audit.channel_errors["C"].power_ratio == pytest.approx(1.0)
    phase = np.angle(analytic_band(measured, SFREQ, (8.0, 12.0)))
    assert set(triangle_winding(phase, np.array([[0, 1, 2]])).ravel()) == {1}


def test_changes_to_retained_channels_are_reported_but_do_not_drive_winding():
    measured = _waves(0.0, 2.2, 1.0, 0.5)
    audit = _audit(measured, _waves(3.0, 2.2, 1.0, 0.5))
    assert audit.retained_channel_rmse > 0.5
    assert audit.winding.introduced == 0


@pytest.mark.parametrize("change", [
    {"held_out": []}, {"held_out": ["Z"]}, {"held_out": ["A", "B"]},
    {"source": ""}, {"band": (10.0, 60.0)}, {"triangles": [[0, 1, 3]]},
    {"triangles": []}, {"triangles": np.empty((0, 3), dtype=int)},
    {"triangles": [[0.5, 1, 2]]},
    {"edge_fraction": True}, {"edge_fraction": float("nan")}, {"edge_fraction": float("inf")},
    {"edge_fraction": "0.1"},
])
def test_invalid_requests_are_refused(change):
    measured = _waves(0.0, 2.2, 1.0, 0.5)
    with pytest.raises(ValueError):
        _audit(measured, measured, **change)


def test_cli_rejects_nonfinite_audit_json(monkeypatch, tmp_path):
    from tools.neurotech_benchmark import reconstruction_topology

    measured = tmp_path / "measured.npz"
    np.savez(measured, data=_waves(0.0, 1.0, 2.0, 3.0), positions=XY,
             channels=np.array(NAMES), sfreq=SFREQ)
    monkeypatch.setattr(
        reconstruction_topology,
        "mne_spline_reconstruction",
        lambda *args, **kwargs: _waves(0.0, 1.0, 2.0, 3.0),
    )
    monkeypatch.setattr(
        reconstruction_topology,
        "audit_reconstruction",
        lambda *args, **kwargs: reconstruction_topology.TopologyAudit(
            source="synthetic", held_out=("C",), band_hz=(8.0, 12.0),
            channel_errors={}, retained_channel_rmse=float("nan"),
            winding=reconstruction_topology.WindingComparison(1, 1, 0, 0, 0, 0, 0),
        ),
    )
    with pytest.raises(ValueError):
        main([str(measured), "--held-out", "C"])


def test_mne_spline_fills_without_seeing_the_held_out_samples(tmp_path, capsys):
    if importlib.util.find_spec("mne") is None or importlib.util.find_spec("scipy") is None:
        if os.environ.get("NTS_STRICT_OPTIONAL_DEPS") == "1":
            pytest.fail("mne and scipy required")
        pytest.skip("needs mne and scipy")
    # Fixed head-frame positions (metres) on a 95 mm sphere, so the test does not
    # depend on which named montages an MNE release ships.
    names = ["Fz", "F3", "F4", "Cz", "C3", "C4", "Pz", "P3", "P4", "Oz"]
    polar = np.radians([45, 60, 60, 0, 45, 45, 45, 60, 60, 90])
    azimuth = np.radians([90, 130, 50, 0, 180, 0, 270, 230, 310, 270])
    positions = 0.095 * np.column_stack((np.sin(polar) * np.cos(azimuth),
                                         np.sin(polar) * np.sin(azimuth), np.cos(polar)))
    phases = 8.0 * positions[:, 1]
    data = np.array([1e-5 * np.cos(2 * np.pi * 10 * TIME + p) for p in phases])
    filled = mne_spline_reconstruction(data, names, positions, ["Cz"], SFREQ)
    corrupted = data.copy()
    corrupted[names.index("Cz")] = 1.0
    again = mne_spline_reconstruction(corrupted, names, positions, ["Cz"], SFREQ)
    np.testing.assert_allclose(filled, again)
    assert np.corrcoef(filled[names.index("Cz")], data[names.index("Cz")])[0, 1] > 0.9

    measured = tmp_path / "measured.npz"
    np.savez(measured, data=data, positions=positions, channels=np.array(names), sfreq=SFREQ)
    capsys.readouterr()  # drop anything the libraries printed while setting up
    assert main([str(measured), "--held-out", "Cz"]) == 0
    [report] = json.loads(capsys.readouterr().out)
    assert report["source"] == "mne_spherical_spline" and report["winding"]["triangles_checked"] > 0
