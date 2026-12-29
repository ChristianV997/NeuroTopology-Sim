import numpy as np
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
    assert result.clock_status == "inconsistent"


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
    assert result.clock_status == "insufficient"


@pytest.mark.parametrize("sfreq", [0, -1, True, float("nan"), float("inf"), 1e-320, 1e10])
def test_rejects_unresolved_frequency(sfreq):
    with pytest.raises(ValueError, match="frequency"):
        audit_stream_packets("eeg", [(0, 1.)], clock_correction_s=0.,
                             arrival_time_s=1., nominal_sfreq_hz=sfreq)


def test_real_inputs_promoted_before_clock_arithmetic():
    times = [np.float32(t) for t in (1000., 1000.01, 1000.02)]
    result = audit_stream_packets("eeg", list(enumerate(times)),
                                  clock_correction_s=np.float32(100000),
                                  arrival_time_s=101001., nominal_sfreq_hz=100)
    assert result.timing.corrected_timestamps_s == tuple(float(t) + 100000. for t in times)
    assert result.max_corrected_interval_error_s == pytest.approx(
        result.max_interval_error_s, abs=1e-10)
    assert result.clock_status == "consistent"


def test_counter_clock_contradiction_and_configurable_tolerance():
    samples = [(0, 1.), (1, 2.), (2, 3.)]
    result = audit(samples)
    assert result.missing_count == 0
    assert result.max_interval_error_s == pytest.approx(.99)
    assert result.clock_status == "inconsistent"
    assert audit(samples, clock_residual_tolerance_s=1.).clock_status == "inconsistent"
    assert audit(samples, clock_residual_tolerance_s=2.).clock_status == "consistent"


def test_corrected_clock_resolution_also_affects_status():
    result = audit_stream_packets("eeg", [(0, 1.), (1, 1.1), (2, 1.2)],
                                  clock_correction_s=1e14, arrival_time_s=1e14 + 2,
                                  nominal_sfreq_hz=10)
    assert result.max_interval_error_s < 1e-10
    assert result.max_corrected_interval_error_s > .001
    assert result.clock_status == "inconsistent"


def test_default_tolerance_scales_for_high_sample_rates():
    result = audit_stream_packets("eeg", [(0, 1.), (1, 1.0002)],
                                  clock_correction_s=0., arrival_time_s=2.,
                                  nominal_sfreq_hz=10000)
    assert result.clock_residual_tolerance_s == pytest.approx(.00001)
    assert result.clock_status == "inconsistent"


def test_small_interval_errors_cannot_hide_accumulated_elapsed_error():
    result = audit((i, 1. + i * .0109) for i in range(1001))
    assert result.max_interval_error_s == pytest.approx(.0009)
    assert result.max_elapsed_error_s == pytest.approx(.9)
    assert result.clock_status == "inconsistent"


def test_legacy_packet_audit_is_not_a_clock_pass():
    from shared.interop.stream_packets import PacketAudit

    result = audit([(0, 1.), (1, 1.01)])
    legacy = PacketAudit(result.timing, result.sample_indices, (), 0, 0.)
    assert legacy.clock_status == "insufficient"


@pytest.mark.parametrize("tolerance", [-1, True, float("nan"), float("inf"), "0.1"])
def test_invalid_clock_tolerance(tolerance):
    with pytest.raises(ValueError, match="tolerance"):
        audit([(0, 1.)], clock_residual_tolerance_s=tolerance)


# Relative clocks and Unix-epoch clocks, whose float resolution is about 2.4e-7 s.
STARTS = [1., 1.7e9]


@pytest.mark.parametrize("start", STARTS)
def test_a_steady_rate_offset_is_drifting_not_scattered(start):
    result = audit((i, start + i * .01 * (1 + 100e-6)) for i in range(5001))
    assert result.rate_offset_ppm == pytest.approx(100., abs=.1)
    assert result.rate_offset_stderr_ppm < .1
    assert result.jitter_s < 1e-6
    assert result.max_elapsed_error_s > result.clock_residual_tolerance_s
    assert result.clock_status == "drifting"


@pytest.mark.parametrize("start", STARTS)
def test_scatter_shows_as_jitter_without_a_rate_offset(start):
    result = audit((i, start + i * .01 + (.0004 if i % 2 else -.0004)) for i in range(1000))
    assert abs(result.rate_offset_ppm) < 1.
    assert result.jitter_s == pytest.approx(.0004, rel=.01)
    assert result.clock_status == "consistent"


@pytest.mark.parametrize("start", STARTS)
def test_rate_fit_follows_sample_indices_across_a_gap(start):
    indices = [*range(10, 20), *range(58, 68)]
    result = audit((i, start + (i - 10) * .01) for i in indices)
    assert result.missing_count == 38
    assert abs(result.rate_offset_ppm) < 1.
    assert result.jitter_s < 1e-6


@pytest.mark.parametrize("count", [1, 2, 9])
def test_too_few_samples_report_no_rate(count):
    result = audit((i, 1. + i * .0105) for i in range(count))
    assert (result.rate_offset_ppm, result.rate_offset_stderr_ppm, result.jitter_s) == (None, None, None)


def test_a_rate_offset_beyond_the_limit_stays_inconsistent():
    samples = [(i, 1. + i * .01 * (1 + 2000e-6)) for i in range(1001)]
    assert audit(samples).clock_status == "inconsistent"
    assert audit(samples, max_rate_offset_ppm=3000.).clock_status == "drifting"


@pytest.mark.parametrize("limit", [-1, True, float("nan"), float("inf"), "500"])
def test_invalid_rate_offset_limit(limit):
    with pytest.raises(ValueError, match="rate offset"):
        audit([(0, 1.)], max_rate_offset_ppm=limit)
