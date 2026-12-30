import pytest
import numpy as np

from shared.interop.stream_timing import audit_stream_timing


def test_separates_source_clock_and_arrival_and_flags_gap():
    result = audit_stream_timing("eeg-1", [1., 1.01, 1.04], clock_correction_s=-0.2,
                                 arrival_time_s=0.9, nominal_sfreq_hz=100)
    assert result.source_timestamps_s == (1., 1.01, 1.04)
    assert result.corrected_timestamps_s == pytest.approx((.8, .81, .84))
    assert result.gap_indices == (2,)
    assert result.arrival_time_s == .9


@pytest.mark.parametrize("times", [[], [1., 1.], [2., 1.], [float('nan')]])
def test_rejects_invalid_source_clock(times):
    with pytest.raises(ValueError):
        audit_stream_timing("eeg", times, clock_correction_s=0., arrival_time_s=1., nominal_sfreq_hz=100)


def test_numpy_clock_samples():
    result = audit_stream_timing("eeg", np.array([1., 1.01]), clock_correction_s=0.,
                                 arrival_time_s=1., nominal_sfreq_hz=100)
    assert result.corrected_timestamps_s == (1., 1.01)
