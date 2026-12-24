"""CPU-only physiology invariants; backend parity runs in neurotech-backends."""
import numpy as np

from shared.data_loaders.physiology_quality import guarded_hrv
from shared.data_loaders.physiology_stream import _resample_channel_causal


def test_hrv_rejects_short_uncovered_and_unstable_intervals():
    assert guarded_hrv([1000.] * 30, 30)[2] == "insufficient_duration"
    assert guarded_hrv([1000.] * 30, 300)[2] == "insufficient_interval_coverage"
    assert guarded_hrv([1000., 1500.] * 150, 300)[2] == "unstable_intervals"
    assert guarded_hrv([1000.] * 300, 300) == (0., 0., "available")


def test_resampling_prefix_is_independent_of_future():
    first, _ = _resample_channel_causal(np.array([0., 10.]), 2., 4.)
    second, _ = _resample_channel_causal(np.array([0., 100.]), 2., 4.)
    np.testing.assert_array_equal(first[:2], second[:2])
