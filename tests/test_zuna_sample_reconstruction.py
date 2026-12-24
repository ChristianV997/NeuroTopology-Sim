from pathlib import Path
import runpy

import numpy as np
import pytest

from tools.neurotech_benchmark.reconstruction import ReconstructionProvenance
from tools.neurotech_benchmark.zuna_mask_plan import plan_zuna_mask
from tools.neurotech_benchmark.zuna_sample_reconstruction import audit_zuna_sample_reconstruction


def fixture():
    observed = np.ones((2, 35), dtype=bool)
    observed[1, 34] = False
    requested = np.zeros_like(observed)
    requested[0, 1] = requested[1, 34] = True
    plan = plan_zuna_mask(observed, requested, sfreq_hz=256)
    measured = np.zeros(observed.shape)
    measured[1, 34] = np.nan
    reconstructed = np.full(observed.shape, np.nan)
    reconstructed[plan.expanded_mask] = 3.
    reconstructed[0, 1] = 2.
    reconstructed[1, 34] = 1e9
    kwargs = dict(observed_mask=observed, requested_mask=requested,
                  model_input_mask=observed & ~plan.expanded_mask,
                  measured_channel_ids=("C1", "C2"), reconstruction_channel_ids=("C1", "C2"),
                  sfreq_hz=256, reference="declared-reference", units="uV",
                  provenance=ReconstructionProvenance("measurement", "prediction", "synthetic", 7))
    return measured, reconstructed, kwargs


def test_separates_requested_collateral_and_unmeasured_without_scoring_fabrications():
    x, y, kwargs = fixture()
    result = audit_zuna_sample_reconstruction(x, y, **kwargs)
    assert (result.requested_measured.count, result.requested_measured.rmse,
            result.requested_measured.mae) == (1, 2., 2.)
    assert (result.collateral_measured.count, result.collateral_measured.rmse,
            result.collateral_measured.mae) == (33, 3., 3.)
    assert result.unmeasured_targets == 1
    assert result.model_input_samples == 35
    assert result.units == "uV" and result.provenance.source == "synthetic"
    assert not result.scientific_pass
    # Even a finite value in an unmeasured cell cannot become a reference.
    x[1, 34], y[1, 34] = -1e9, -1e9
    assert audit_zuna_sample_reconstruction(x, y, **kwargs) == result


def test_pooled_errors_are_not_mean_absolute_error_mislabeled_as_rmse():
    x, y, kwargs = fixture()
    kwargs["requested_mask"][0, 2] = True
    y[0, 2] = 4.
    result = audit_zuna_sample_reconstruction(x, y, **kwargs)
    assert result.requested_measured.count == 2
    assert result.requested_measured.rmse == pytest.approx(np.sqrt(10))
    assert result.requested_measured.mae == pytest.approx(3.)
    assert result.collateral_measured.count == 32


def test_rejects_target_leakage_and_unaccounted_extra_withholding():
    x, y, kwargs = fixture()
    leaked = kwargs["model_input_mask"].copy()
    leaked[0, 1] = True
    with pytest.raises(ValueError, match="leakage"):
        audit_zuna_sample_reconstruction(x, y, **(kwargs | {"model_input_mask": leaked}))
    withheld = kwargs["model_input_mask"].copy()
    withheld[0, 34] = False
    with pytest.raises(ValueError, match="leakage"):
        audit_zuna_sample_reconstruction(x, y, **(kwargs | {"model_input_mask": withheld}))


def test_no_targets_and_only_unmeasured_targets_are_undefined():
    x = np.zeros((1, 32))
    observed = np.ones_like(x, dtype=bool)
    requested = np.zeros_like(observed)
    kwargs = dict(observed_mask=observed, requested_mask=requested, model_input_mask=observed.copy(),
                  measured_channel_ids=("C1",), reconstruction_channel_ids=("C1",),
                  sfreq_hz=256, reference="ref", units="V",
                  provenance=ReconstructionProvenance("m", "r", "synthetic"))
    result = audit_zuna_sample_reconstruction(x, np.full_like(x, np.nan), **kwargs)
    assert result.requested_measured.count == result.collateral_measured.count == 0
    assert result.requested_measured.rmse is result.collateral_measured.mae is None
    assert result.unmeasured_targets == 0
    observed[:] = False
    kwargs["model_input_mask"][:] = False
    result = audit_zuna_sample_reconstruction(np.full_like(x, np.nan), x, **kwargs)
    assert result.unmeasured_targets == 32
    assert result.requested_measured.rmse is result.collateral_measured.rmse is None


@pytest.mark.parametrize("change", [
    {"sfreq_hz": 250}, {"units": ""}, {"reference": " "},
    {"reconstruction_channel_ids": ("C2", "C1")},
    {"measured_channel_ids": ("C1", "C1")},
    {"model_input_mask": np.ones((2, 35), dtype=int)},
    {"requested_mask": np.zeros((2, 34), dtype=bool)},
    {"provenance": ReconstructionProvenance("m", "r", "unknown")},
])
def test_rejects_invalid_metadata_and_masks(change):
    x, y, kwargs = fixture()
    with pytest.raises(ValueError):
        audit_zuna_sample_reconstruction(x, y, **(kwargs | change))


@pytest.mark.parametrize("which", ["shape", "complex", "observed_nan", "target_inf", "overflow"])
def test_rejects_invalid_signals(which):
    x, y, kwargs = fixture()
    if which == "shape":
        y = y[:, :-1]
    elif which == "complex":
        y = y.astype(complex)
    elif which == "observed_nan":
        x[0, 34] = np.nan
    elif which == "target_inf":
        y[1, 34] = np.inf
    else:
        x[0, 1], y[0, 1] = -1e308, 1e308
    with pytest.raises(ValueError):
        audit_zuna_sample_reconstruction(x, y, **kwargs)


@pytest.mark.parametrize("field", ["measured", "reconstructed", "observed_mask",
                                   "requested_mask", "model_input_mask"])
def test_rejects_masked_arrays_even_with_empty_mask(field):
    x, y, kwargs = fixture()
    if field == "measured":
        x = np.ma.array(x, mask=False)
    elif field == "reconstructed":
        y = np.ma.array(y, mask=False)
    else:
        kwargs[field] = np.ma.array(kwargs[field], mask=False)
    with pytest.raises(ValueError, match="masked arrays"):
        audit_zuna_sample_reconstruction(x, y, **kwargs)


def test_rejects_hidden_missing_reference_and_lossy_integer_conversion():
    x, y, kwargs = fixture()
    x = np.ma.array(x, mask=kwargs["requested_mask"])
    with pytest.raises(ValueError, match="masked arrays"):
        audit_zuna_sample_reconstruction(x, y, **kwargs)
    x = np.full(x.shape, 2**53, dtype=np.int64)
    y = x.copy()
    y[0, 1] += 1
    y[1, 34] = 2**53
    with pytest.raises(ValueError, match="lossy integer"):
        audit_zuna_sample_reconstruction(x, y, **kwargs)
    # Exactly representable large integers remain usable.
    y[0, 1] = 2**53 + 2
    result = audit_zuna_sample_reconstruction(x, y, **kwargs)
    assert result.requested_measured.rmse == 2.


def test_rejects_unsigned_integer_rounding_and_extended_float_loss():
    x, y, kwargs = fixture()
    x = np.full(x.shape, np.iinfo(np.uint64).max, dtype=np.uint64)
    with pytest.raises(ValueError, match="lossy integer"):
        audit_zuna_sample_reconstruction(x, y, **kwargs)
    if np.finfo(np.longdouble).nmant > np.finfo(np.float64).nmant:
        x = np.ones(x.shape, dtype=np.longdouble)
        x[0, 1] += np.finfo(np.longdouble).eps
        with pytest.raises(ValueError, match="lossy float64"):
            audit_zuna_sample_reconstruction(x, y, **kwargs)


def test_rejects_self_reference_and_overlapping_views():
    x, y, kwargs = fixture()
    for prediction in (x, x.view()):
        with pytest.raises(ValueError, match="share memory"):
            audit_zuna_sample_reconstruction(x, prediction, **kwargs)
    kwargs["provenance"] = ReconstructionProvenance("same", "same", "model_output")
    with pytest.raises(ValueError, match="IDs must differ"):
        audit_zuna_sample_reconstruction(x, y, **kwargs)


def test_ci_registers_sample_scorer():
    root = Path(__file__).resolve().parents[1]
    component = runpy.run_path(str(root / ".github/workflows/round6_experimental_tests.py"))[
        "COMPONENTS"
    ]["neurotech_foundation_audit"]
    implementation = "tools/neurotech_benchmark/zuna_sample_reconstruction.py"
    test = "tests/test_zuna_sample_reconstruction.py"
    assert {"implementation": implementation, "test": test} in component["candidate_pairs"]
    assert test in component["tests"]
    assert test in (root / ".github/workflows/required-checks.yml").read_text(encoding="utf-8")
