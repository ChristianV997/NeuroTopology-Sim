from dataclasses import replace

import numpy as np
import pytest

from tools.heartbeat_report_alignment import ReportMarker, measure_synthetic_hep, split_subjects


def inputs(**changes):
    eeg = np.full((1, 100), 10.0)
    ecg = np.full(100, 2.0)
    for r in (40, 55):
        eeg[0, r + 1] += 2
        ecg[r + 1] += 1
    args = dict(subject="p1", session="s1", origin="synthetic", sfreq=100,
                channel_ids=("Cz",), eeg_units="V", ecg_units="V", eeg=eeg, ecg=ecg,
                r_peaks=(31, 40, 55, 64), reports=(ReportMarker(70, 75, 3, 70, 80),),
                boundary_samples=(), epoch_offsets=(-3, 3), baseline_offsets=(-3, -1),
                lookback_samples=40, guard_samples=5)
    args.update(changes)
    return args


def test_known_answer_baseline_alignment_and_cardiac_reference():
    result = measure_synthetic_hep(**inputs())
    report, = result.reports
    assert (report.window_start, report.window_stop, report.status) == (30, 65, "ok")
    assert (report.candidate_peaks, report.accepted_peaks, report.edge_rejected) == (4, (40, 55), 2)
    np.testing.assert_allclose(report.eeg_mean, [[0, 0, 0, 0, 2, 0]])
    np.testing.assert_allclose(report.ecg_mean, [0, 0, 0, 0, 1, 0])
    assert report.eeg_ecg_waveform_correlation == pytest.approx((1.,))
    assert result.origin == "synthetic" and result.baseline_offsets == (-3, -1)


def test_no_post_onset_or_guard_samples_and_missing_label_preserved():
    report = measure_synthetic_hep(**inputs(
        r_peaks=(40, 55, 65, 69, 71), reports=(ReportMarker(70, 75, None, 70, 80),),
    )).reports[0]
    assert report.marker.depth is None
    assert report.accepted_peaks == (40, 55)
    assert report.candidate_peaks == 2


def test_later_registration_and_future_signal_do_not_move_the_cutoff():
    original = measure_synthetic_hep(**inputs()).reports[0]
    args = inputs(reports=(ReportMarker(70, 90, 3, 70, 95),))
    args["eeg"][:, 65:] = 1e100
    args["ecg"][65:] = -1e100
    changed = measure_synthetic_hep(**args).reports[0]
    assert changed.accepted_peaks == original.accepted_peaks
    assert changed.eeg_mean == original.eeg_mean and changed.ecg_mean == original.ecg_mean


def test_explicit_earlier_click_moves_cutoff_without_changing_report_onset():
    report = measure_synthetic_hep(**inputs(reports=(ReportMarker(70, 75, 3, 62, 80),))).reports[0]
    assert (report.window_start, report.window_stop) == (22, 57)
    assert report.marker.onset_sample == 70 and report.accepted_peaks == (31, 40)
    with pytest.raises(ValueError):
        measure_synthetic_hep(**inputs(reports=(ReportMarker(70, 75, 3, 71, 80),)))


def test_flat_ecg_correlation_is_undefined_not_zero():
    result = measure_synthetic_hep(**inputs(ecg=np.zeros(100)))
    assert result.reports[0].eeg_ecg_waveform_correlation == (None,)
    assert result.reports[0].ecg_mean == (0.,) * 6


def test_gaps_and_prior_report_overlap_abstain():
    gap = measure_synthetic_hep(**inputs(boundary_samples=(50,))).reports[0]
    assert gap.status == "discontinuity" and gap.eeg_mean is None
    result = measure_synthetic_hep(**inputs(reports=(ReportMarker(45, 49, 2, 45, 52),
                                                     ReportMarker(70, 75, 3, 70, 80))))
    assert result.reports[0].status == "ok"
    assert result.reports[1].status == "prior_report_overlap"
    assert not result.reports[1].accepted_peaks
    late_confidence = measure_synthetic_hep(**inputs(
        reports=(ReportMarker(20, 25, 2, 20, 40), ReportMarker(70, 75, 3, 70, 80)),
    )).reports[1]
    assert late_confidence.status == "prior_report_overlap"
    assert not late_confidence.accepted_peaks
    early = measure_synthetic_hep(**inputs(reports=(ReportMarker(20, 25, 1, 20, 28),))).reports[0]
    assert early.status == "insufficient_pre_window"
    empty = measure_synthetic_hep(**inputs(r_peaks=())).reports[0]
    assert empty.status == "no_eligible_peaks" and empty.ecg_mean is None


@pytest.mark.parametrize("changes", [
    {"origin": "measured"}, {"sfreq": float("nan")}, {"sfreq": 10**1000},
    {"channel_ids": "Cz"}, {"ecg_units": "mV"}, {"eeg": [[float("nan")] * 100]},
    {"ecg": np.zeros(99)}, {"r_peaks": (40, 40)}, {"r_peaks": (101,)},
    {"boundary_samples": (50, 49)}, {"baseline_offsets": (-1, 1)},
    {"epoch_offsets": (-3, 0)}, {"guard_samples": 40},
    {"reports": (ReportMarker(70, 75, 6, 70, 80),)},
    {"reports": (ReportMarker(70, 75, 1, 70, 80), ReportMarker(74, 80, 2, 74, 85))},
    {"reports": (ReportMarker(70, 75, 1, None, 80),)},
    {"reports": (ReportMarker(70, 75, 1, 70, None),)},
])
def test_invalid_contract_fails_closed(changes):
    with pytest.raises(ValueError):
        measure_synthetic_hep(**inputs(**changes))


def test_subject_split_keeps_sessions_together():
    a = measure_synthetic_hep(**inputs())
    b = replace(a, session="s2")
    c = replace(a, subject="p2")
    train, test = split_subjects([a, b, c], train_subjects=["p1"], test_subjects=["p2"])
    assert train == (a, b) and test == (c,)
    for tr, te in ((["p1"], ["p1", "p2"]), (["p1"], ["p3"]), (["p1", "p1"], ["p2"])):
        with pytest.raises(ValueError):
            split_subjects([a, b, c], train_subjects=tr, test_subjects=te)
    with pytest.raises(ValueError):
        split_subjects([a, a, c], train_subjects=["p1"], test_subjects=["p2"])


def test_overflow_and_processing_budget_rejected(monkeypatch):
    import tools.heartbeat_report_alignment as hep

    args = inputs()
    args["eeg"][0, 37:39] = 1e308
    with pytest.raises(ValueError, match="nonfinite"):
        measure_synthetic_hep(**args)
    monkeypatch.setattr(hep, "MAX_EPOCH_VALUES", 10)
    with pytest.raises(ValueError, match="limit"):
        measure_synthetic_hep(**inputs())
