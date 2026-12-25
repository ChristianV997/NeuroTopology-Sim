"""Synthetic checks of the edgeofpy avalanche surrogate control."""
import json
import os

import numpy as np
import pytest

from tools.neurotech_benchmark import avalanche_control as control


def _require_edgeofpy():
    try:
        import edgeofpy  # noqa: F401
    except ImportError:
        if os.environ.get("NTS_STRICT_OPTIONAL_DEPS") == "1":
            raise
        pytest.skip("edgeofpy not installed")


def _coincident_bursts(n_channels=16, n_samples=20000, n_bursts=60, seed=3):
    """Independent noise with rare samples where every channel jumps together."""
    rng = np.random.default_rng(seed)
    data = rng.standard_normal((n_channels, n_samples))
    at = np.linspace(100, n_samples - 100, n_bursts).astype(int)
    data[:, at] += 10.0
    return data


@pytest.mark.parametrize("kwargs", [
    {"threshold": 0}, {"threshold": "auto"}, {"threshold": True},
    {"max_iei_s": 0.0001}, {"n_surrogates": 0}, {"n_surrogates": 2.5}, {"seed": -1},
])
def test_rejects_invalid_parameters_before_loading_the_backend(kwargs):
    with pytest.raises(ValueError):
        control.avalanche_control(_coincident_bursts(), 250.0, **kwargs)


@pytest.mark.parametrize("data", [
    np.zeros((4, 100)), np.ones(100), np.ones((1, 100)),
    np.full((2, 100), np.nan), np.arange(200).reshape(2, 100),
])
def test_rejects_unusable_data(data):
    with pytest.raises(ValueError):
        control.avalanche_control(data, 250.0)


def test_surrogate_comparison_orders_ties_and_missing_values():
    assert control._compare(None, [1.0])["p_two_sided"] is None
    assert control._compare(1.0, [None, None])["n_null"] == 0
    assert control._compare(5.0, [5.0] * 19)["p_two_sided"] == 1.0
    assert control._compare(9.0, [1.0] * 19)["p_two_sided"] == pytest.approx(0.1)


def test_coincident_bursts_are_larger_than_either_surrogate(tmp_path, capsys):
    _require_edgeofpy()
    path = tmp_path / "bursts.npy"
    np.save(path, _coincident_bursts())
    capsys.readouterr()
    assert control.main([str(path), "--sfreq", "250", "--threshold", "4", "--surrogates", "19"]) == 0
    report = json.loads(capsys.readouterr().out)
    observed = report["observed"]
    assert observed["n_avalanches"] >= 55 and observed["mean_size"] > 10
    for null in report["nulls"].values():
        assert null["mean_size"]["n_null"] == 19
        assert null["mean_size"]["null_mean"] < observed["mean_size"]
        assert null["mean_size"]["p_two_sided"] == pytest.approx(0.1)
    assert report["exponents"]["status"] == "too_few_avalanches"
    assert report["criticality_claim"] is False


def test_exponents_stay_json_safe_with_many_avalanches():
    _require_edgeofpy()
    report = control.avalanche_control(_coincident_bursts(n_bursts=300), 250.0, threshold=4.0,
                                       n_surrogates=1)
    assert report["observed"]["n_avalanches"] >= control.MIN_AVALANCHES_FOR_DCC
    assert report["exponents"]["status"] in {"fitted", "fit_failed"}
    json.dumps(report, allow_nan=False)
