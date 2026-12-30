"""Synthetic regressions for the limits of Level M/T signal proxies."""

import math

import pytest

from sciencer_d.btc_icft.level_m.eeg_signal_features import (
    _compute_entropy,
    _compute_lzc,
    _lz76_phrase_count,
    build_feature_quality_report,
    signal_feature_semantics,
)
from sciencer_d.btc_icft.level_t.eeg_signal_topology import (
    _pearson_proxy,
    build_topology_quality_report,
    compute_topology_from_channels,
    signal_topology_semantics,
)


@pytest.mark.parametrize("offset", [1e12, -1e12])
def test_entropy_preserves_representable_variation_at_large_offset(offset):
    expected = math.log(2) / math.log(10)
    assert _compute_entropy([0., 1.]) == pytest.approx(expected)
    assert _compute_entropy([offset, offset + 1.]) == pytest.approx(expected)
    assert _compute_entropy([offset, offset]) == 0.0


@pytest.mark.parametrize("values", [[0., 5e-324], [-1e308, 1e308]])
def test_entropy_handles_extreme_finite_spans(values):
    assert _compute_entropy(values) == pytest.approx(math.log(2) / math.log(10))


@pytest.mark.parametrize("scale", [1e-150, 1e-6, 1.0, 1e6, 1e150])
def test_triangle_quality_is_invariant_to_signal_units(scale):
    x = [0.0, 1.0, 2.0, 3.0]
    y = [1.0, 0.0, 3.0, 2.0]
    channels = [[scale * v for v in ch] for ch in (x, y, [-v for v in x])]
    assert _pearson_proxy(channels[0], channels[1]) == pytest.approx(0.6)
    assert _pearson_proxy(channels[0], channels[2]) == pytest.approx(-1.0)
    assert compute_topology_from_channels(channels)[4:] == (1, 1, 1.0)


def test_pairwise_scaling_and_degenerate_channels():
    x = [-1.0, -1.0, 1.0, 1.0]
    y = [-1.0, 1.0, -1.0, 1.0]
    z = [-1.0, 1.0, 1.0, -1.0]
    assert _pearson_proxy([v * 1e-150 for v in x], [v * 1e150 for v in x]) == pytest.approx(1.0)
    assert compute_topology_from_channels([x, y, z])[4:] == (1, 0, 0.0)
    assert _pearson_proxy([2.0] * 4, x) == 0.0
    assert _pearson_proxy([1.0], [2.0]) == 0.0
    with pytest.raises(ValueError, match="equal-length"):
        _pearson_proxy(x, y[:2])


@pytest.mark.parametrize("offset", [1e16, -1e16])
def test_large_representable_offsets_preserve_correlation_and_triangle_quality(offset):
    channels = [[0.0, 2.0, 2.0], [2.0, 0.0, 2.0], [2.0, 2.0, 0.0]]
    shifted = [[v + offset for v in ch] for ch in channels]
    for i, j in ((0, 1), (0, 2), (1, 2)):
        assert _pearson_proxy(shifted[i], shifted[j]) == pytest.approx(-0.5)
    assert compute_topology_from_channels(channels)[4:] == (1, 1, 1.0)
    assert compute_topology_from_channels(shifted)[4:] == (1, 1, 1.0)


def test_correlation_handles_opposite_sign_extremes():
    x = [-1e308, 0.0, 1e308]
    assert _pearson_proxy(x, [-v for v in x]) == pytest.approx(-1.0)


def test_histogram_is_order_blind_but_lz76_is_not():
    grouped = [0, 0, 0, 0, 1, 1, 1, 1]        # bits 00001111
    alternating = [0, 1, 0, 1, 0, 1, 0, 1]    # bits 01010101
    mixed = [1, 0, 1, 1, 0, 1, 0, 0]          # bits 10110100, same histogram
    assert _compute_entropy(grouped) == pytest.approx(_compute_entropy(alternating))
    assert _compute_entropy(grouped) == pytest.approx(_compute_entropy(mixed))
    # LZ76 phrase counts are 3, 3 and 5, so the normalised values are 3/8, 3/8 and 5/8.
    assert _compute_lzc(grouped) == pytest.approx(3 / 8)
    assert _compute_lzc(alternating) == pytest.approx(3 / 8)
    assert _compute_lzc(mixed) == pytest.approx(5 / 8)


def test_lz76_phrase_count_matches_worked_example():
    assert _lz76_phrase_count("0001101001000101") == 6


def test_absolute_correlations_count_anticorrelated_pairs():
    x = [0.0, 1.0, 0.0, 1.0]
    channels = [x, [-v for v in x], [v + 3 for v in x]]
    result = compute_topology_from_channels(channels)
    assert result[4:] == (1, 1, 1.0)
    # A common time permutation and a channel permutation preserve these
    # proxies; neither encodes a spatial winding or a directed route.
    permuted = [[ch[i] for i in (2, 0, 3, 1)] for ch in channels[::-1]]
    assert compute_topology_from_channels(permuted) == pytest.approx(result)


def test_no_valid_triangles_does_not_force_zero_mean_difference():
    result = compute_topology_from_channels([[0.0] * 4, [2.0] * 4, [4.0] * 4])
    net, absolute, excess, density, triangles, valid, quality = result
    assert (triangles, valid, quality) == (1, 0, 0.0)
    assert absolute > 0
    assert density == pytest.approx(absolute)  # denominator is max(valid, 1)
    assert excess == pytest.approx(max(absolute - abs(net), 0))


def test_empty_reports_keep_semantics_without_passing_quality():
    m = build_feature_quality_report([], [])
    t = build_topology_quality_report([], [])
    assert not m["quality_passed"]
    assert not t["quality_passed"]
    assert m["feature_semantics"] == signal_feature_semantics()
    assert t["feature_semantics"] == signal_topology_semantics()
    assert m["feature_semantics"]["spectral_power_proxy"]["spectral_decomposition"] is False
    assert t["feature_semantics"]["spatial_winding_or_topological_invariant"] is False
