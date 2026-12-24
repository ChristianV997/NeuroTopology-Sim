import pytest

from shared.interop.stream_packets import MAX_SAMPLES, audit_stream_packets


def audit(samples, **kwargs):
    return audit_stream_packets("eeg", samples, clock_correction_s=-.2,
                                arrival_time_s=2., nominal_sfreq_hz=100, **kwargs)


def test_counter_loss_is_distinct_from_timestamp_gap():
    result = audit([(10, 1.), (11, 1.01), (14, 1.04), (15, 1.08)])
    assert result.missing_index_ranges == ((12, 13),)
    assert result.missing_count == 2
    assert result.timing.gap_indices == (2, 3)
    assert result.timing.corrected_timestamps_s[0] == pytest.approx(.8)
    assert result.max_interval_error_s == pytest.approx(.03)


@pytest.mark.parametrize("samples", [
    [], [(1, 1.), (1, 1.1)], [(2, 1.), (0, 1.1)],
    [(True, 1.)], [(-1, 1.)], [(2**63, 1.)], [(0, float("nan"))],
    [(0, 2.), (1, 1.)], ["bad"],
])
def test_invalid_packets_fail_closed(samples):
    with pytest.raises(ValueError):
        audit(samples)


def test_bounded_iterator():
    with pytest.raises(ValueError, match="limit"):
        audit((i, float(i)) for i in range(MAX_SAMPLES + 1))


def test_no_fabricated_loss_at_boundaries():
    result = audit([(800, 1.)])
    assert result.missing_count == 0
    assert result.missing_index_ranges == ()
    assert result.max_interval_error_s == 0


@pytest.mark.parametrize("sfreq", [0, -1, True, float("nan"), float("inf"), 1e-320, 1e10])
def test_rejects_unresolved_frequency(sfreq):
    with pytest.raises(ValueError, match="frequency"):
        audit_stream_packets("eeg", [(0, 1.)], clock_correction_s=0.,
                             arrival_time_s=1., nominal_sfreq_hz=sfreq)
