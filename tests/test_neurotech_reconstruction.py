"""Known-answer synthetic reconstruction audits; no model or dataset access."""
from dataclasses import asdict
import json

import numpy as np
import pytest

from tools.neurotech_benchmark.reconstruction import (
    ReconstructionProvenance,
    audit_reconstruction,
)


def fixture(n=256, scale=1.):
    t = np.arange(n) / 128
    wave = scale * np.sin(2 * np.pi * 10 * t)
    x = np.broadcast_to(wave, (2, 3, n)).copy()
    y = x.copy()
    # Excluded channels have no asserted measurement or prediction.
    x[:, 2] = np.nan
    y[:, 2] = np.nan
    kw = dict(
        measured_mask=np.array([[True, False, False], [True, False, False]]),
        masked_mask=np.array([[False, True, False], [False, True, False]]),
        measured_channel_ids=("C1", "C2", "C3"),
        reconstruction_channel_ids=("C1", "C2", "C3"),
        sfreq_hz=128., reference="average", units="V",
        provenance=ReconstructionProvenance("synthetic-reference", "synthetic-fixture", "synthetic", 7),
    )
    return x, y, kw


def test_exact_reconstruction_and_provenance_do_not_modify_measurements():
    x, y, kw = fixture()
    before_x, before_y = x.copy(), y.copy()
    result = audit_reconstruction(x, y, **kw)
    assert len(result.channels) == 4
    assert {r.role for r in result.channels} == {"measured", "masked"}
    for row in result.channels:
        assert row.rmse == row.mae == row.relative_rmse == 0
        assert row.correlation == pytest.approx(1)
        assert row.relative_spectral_error == 0
        assert row.phase_mae_rad == pytest.approx(0)
        assert row.phase_reference_power_coverage == pytest.approx(1)
    assert result.provenance.source == "synthetic" and result.provenance.seed == 7
    assert not result.scientific_pass
    assert result.summaries["masked"]["rmse"].defined == 2
    json.dumps(asdict(result), allow_nan=False)
    np.testing.assert_array_equal(x, before_x)
    np.testing.assert_array_equal(y, before_y)


def test_masked_phase_shift_and_band_power_have_known_answers():
    x, y, kw = fixture()
    t = np.arange(256) / 128
    y[:, 1] = np.cos(2 * np.pi * 10 * t)
    result = audit_reconstruction(x, y, **kw)
    masked = [r for r in result.channels if r.role == "masked"]
    for row in masked:
        assert row.rmse == pytest.approx(1)
        assert row.correlation == pytest.approx(0, abs=1e-12)
        assert row.phase_mae_rad == pytest.approx(np.pi / 2)
        assert row.relative_spectral_error == pytest.approx(0, abs=1e-12)
        alpha = next(b for b in row.bands if b.band_hz == (8., 13.))
        assert alpha.measured == pytest.approx(0.5)
        assert alpha.reconstructed == pytest.approx(0.5)
    assert result.summaries["measured"]["rmse"].mean == 0


@pytest.mark.parametrize("scale", [1., 1e-6, 1e-90])
def test_relative_errors_are_scale_invariant(scale):
    x, y, kw = fixture(scale=scale)
    y[:, 1] *= 2
    result = audit_reconstruction(x, y, **kw)
    row = next(r for r in result.channels if r.role == "masked")
    assert row.relative_rmse == pytest.approx(1)
    assert row.relative_spectral_error == pytest.approx(3)
    assert row.phase_mae_rad == pytest.approx(0, abs=1e-12)


def test_zero_reference_and_zero_prediction_are_not_invented_phase():
    x, y, kw = fixture()
    x[0, 1] = 0
    y[1, 1] = 0
    result = audit_reconstruction(x, y, **kw)
    a, b = [r for r in result.channels if r.role == "masked"]
    assert a.relative_rmse is a.correlation is a.relative_spectral_error is None
    assert a.phase_mae_rad is a.phase_reference_power_coverage is None
    assert b.relative_rmse == pytest.approx(1)
    assert b.relative_spectral_error == pytest.approx(1)
    assert b.correlation is b.phase_mae_rad is None
    assert b.phase_reference_power_coverage == 0
    assert result.summaries["masked"]["phase_mae_rad"].defined == 0


def test_observed_distortion_is_separate_from_masked_error():
    x, y, kw = fixture()
    y[:, 0] = -x[:, 0]
    result = audit_reconstruction(x, y, **kw)
    assert result.summaries["measured"]["correlation"].mean == pytest.approx(-1)
    assert result.summaries["measured"]["rmse"].mean > 0
    assert result.summaries["masked"]["rmse"].mean == 0
    np.testing.assert_array_equal(x[:, 0], x[:, 1])


def test_unresolved_bands_and_nyquist_phase_are_undefined():
    x, y, kw = fixture(n=5)
    kw["sfreq_hz"] = 10.
    x[:, :2] = np.array([1., -1., 1., -1., 1.])
    y[:, :2] = x[:, :2]
    row = audit_reconstruction(x, y, **kw).channels[0]
    assert next(b for b in row.bands if b.band_hz == (8., 13.)).measured is None
    x, y, kw = fixture()
    x[:, :2] = (-1.) ** np.arange(256)
    y[:, :2] = x[:, :2]
    row = audit_reconstruction(x, y, **kw).channels[0]
    assert row.phase_mae_rad is None and row.phase_reference_power_coverage is None


@pytest.mark.parametrize("change,match", [
    ({"measured_mask": [[1, 0, 0], [1, 0, 0]]}, "boolean"),
    ({"masked_mask": [[True, False, False], [False, True, False]]}, "disjoint"),
    ({"masked_mask": [[False, False, False], [False, True, False]]}, "disjoint"),
    ({"reconstruction_channel_ids": ("C2", "C1", "C3")}, "order"),
    ({"measured_channel_ids": ("C1", "C1", "C3")}, "unique"),
    ({"sfreq_hz": float("nan")}, "frequency"),
    ({"sfreq_hz": 0}, "frequency"),
    ({"reference": ""}, "reference"),
    ({"provenance": None}, "provenance"),
    ({"provenance": ReconstructionProvenance("x", "y", "unknown")}, "source"),
    ({"provenance": ReconstructionProvenance("x", "y", "synthetic", -1)}, "seed"),
])
def test_rejects_invalid_contract(change, match):
    x, y, kw = fixture()
    kw.update(change)
    with pytest.raises(ValueError, match=match):
        audit_reconstruction(x, y, **kw)


def test_rejects_nonfinite_scored_values_complex_and_shape_mismatch():
    x, y, kw = fixture()
    y[0, 1, 0] = np.inf
    with pytest.raises(ValueError, match="finite"):
        audit_reconstruction(x, y, **kw)
    with pytest.raises(ValueError, match="real numeric"):
        audit_reconstruction(x.astype(complex), y, **kw)
    with pytest.raises(ValueError, match="matching signal shapes"):
        audit_reconstruction(x, y[..., :-1], **kw)


def test_rejects_numeric_overflow_instead_of_emitting_nonfinite_metrics():
    x, y, kw = fixture()
    x[:, :2] = 1e308
    y[:, :2] = -1e308
    with pytest.raises(ValueError, match="numerical audit range"):
        audit_reconstruction(x, y, **kw)
