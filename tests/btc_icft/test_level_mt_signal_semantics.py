"""Known-answer synthetic checks for legacy Level M/T signal semantics."""
import math

import pytest

from sciencer_d.btc_icft.level_m.eeg_signal_features import (
    _compute_entropy, extract_features_for_window, signal_feature_semantics,
)
from sciencer_d.btc_icft.level_t.eeg_signal_topology import (
    compute_topology_from_channels, signal_topology_semantics,
)


def _window(tmp_path, rows):
    path = tmp_path / "synthetic.csv"
    path.write_text("# channels: 2\n# sample_rate: 100\na,b\n" +
                    "\n".join(f"{a},{b}" for a, b in rows) + "\n")
    return dict(file_path=str(path), row_id="synthetic", window_id="w",
                window_start_s=0, window_end_s=len(rows)/100,
                sample_start=0, sample_end=len(rows), n_channels=2,
                n_samples=len(rows), sample_rate_hz=100, status="ok")


def test_pooled_mean_square_and_histogram(tmp_path):
    rows = [(1., -1.), (1., -1.), (1., -1.), (1., -1.)]
    a = extract_features_for_window("synthetic", _window(tmp_path, rows))
    assert a.spectral_power_proxy == pytest.approx(1)
    assert a.entropy_proxy == pytest.approx(math.log(2)/math.log(10))
    b = extract_features_for_window("synthetic", _window(tmp_path, [(3*x, 3*y) for x,y in rows]))
    assert b.spectral_power_proxy == pytest.approx(9)
    assert b.entropy_proxy == pytest.approx(a.entropy_proxy)
    assert signal_feature_semantics()["spectral_power_proxy"]["spectral_decomposition"] is False


def test_histogram_does_not_measure_temporal_order():
    assert _compute_entropy([0., 0., 1., 1.]) == pytest.approx(
        _compute_entropy([0., 1., 0., 1.]))


def test_channel_mean_proxies_and_rescaling():
    channels = [[0., 2., 0., 2.], [2., 4., 2., 4.], [4., 6., 4., 6.]]
    base = compute_topology_from_channels(channels)
    assert base[:3] == pytest.approx((-4/3, 8/3, 4/3))
    assert base[4:] == (1, 1, 1.)
    scaled = compute_topology_from_channels([[3*x for x in ch] for ch in channels])
    assert scaled[:4] == pytest.approx(tuple(3*x for x in base[:4]))
    assert scaled[4:] == base[4:]
    permuted = compute_topology_from_channels(channels[::-1])
    assert permuted == pytest.approx(base)
    assert signal_topology_semantics()["spatial_winding_or_topological_invariant"] is False


def test_channel_offsets_change_mean_proxies_not_correlations():
    channels = [[0., 2., 0., 2.], [2., 4., 2., 4.], [4., 6., 4., 6.]]
    base = compute_topology_from_channels(channels)
    shifted = compute_topology_from_channels([channels[0], channels[1], [x+10 for x in channels[2]]])
    assert shifted[1] > base[1]
    assert shifted[4:] == base[4:]
