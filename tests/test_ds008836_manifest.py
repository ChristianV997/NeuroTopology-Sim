from dataclasses import asdict

import pytest

from tools.neurotech_benchmark.ds008836_manifest import (
    MAX_EVENTS, build_report_window_manifest,
)


def event(sample, kind, block="silent_probe", **fields):
    try:
        onset = str(int(sample) / 500)
    except (TypeError, ValueError):
        onset = "n/a"
    return dict(sample=str(sample), onset=onset, trial_type=kind, block=block, **fields)


def manifest(rows, **changes):
    args = dict(participant="sub-001", session="ses-1", dataset_version="1.0.3",
                sfreq=500, n_samples=50000, window_samples=100, guard_samples=10)
    args.update(changes)
    return build_report_window_manifest(rows, **args)


def report(sample=10000, block="silent_probe", kind="prompt_window_begin", depth="3"):
    delay = 2000 if kind == "report_window_begin" else 4500
    trigger = [event(sample - 8, "clicker_press", block)] if kind == "report_window_begin" else []
    return trigger + [event(sample, kind, block), event(sample + delay, "depth_rating", block, depth=depth),
                      event(sample + delay + 5000, "confidence_rating", block, confidence="4")]


def test_pre_onset_only_and_explicit_retrospective_labels():
    rows = report() + report(30000, "sapo_emerge", "report_window_begin", "5")
    result = manifest(reversed(rows))
    assert result == manifest(rows)
    assert result.dataset_id == "ds008836" and not result.exclusions
    a, b = result.windows
    assert (a.start, a.stop, a.onset_sample, a.depth_sample) == (9890, 9990, 10000, 14500)
    assert (a.depth, a.confidence, a.confidence_status) == (3, 4, "observed")
    assert a.rating_scope == "retrospective_deepest_since_previous_response"
    assert (b.block, b.onset_type, b.depth) == ("sapo_emerge", "report_window_begin", 5)
    assert (b.anchor_sample, b.stop) == (29992, 29982)
    assert all(w.stop <= w.onset_sample for w in result.windows)
    changed = manifest(report(depth="2"))
    assert changed.event_projection_sha256 != manifest(report()).event_projection_sha256
    assert asdict(a)["depth"] == 3


def test_emerge_requires_unique_same_block_trigger_and_excludes_earlier_clicks():
    rows = report(10000, "silent_emerge", "report_window_begin")
    assert manifest(rows).windows[0].anchor_sample == 9992
    assert manifest(rows[1:]).exclusions[0].reason == "missing_or_ambiguous_emerge_trigger"
    wrong = [dict(row) for row in rows]
    wrong[0]["block"] = "sapo_emerge"
    assert manifest(wrong).exclusions[0].reason == "missing_or_ambiguous_emerge_trigger"
    assert manifest(rows + [event(9990, "clicker_press", "silent_emerge")]).exclusions[0].reason == "missing_or_ambiguous_emerge_trigger"
    assert manifest(rows + [event(9890, "clicker_press", "silent_emerge")]).exclusions[0].reason == "prior_report_or_clicker_in_window"
    same = [dict(row) for row in rows]
    same[0]["sample"] = "10000"
    same[0]["onset"] = "20"
    assert manifest(same).windows[0].anchor_sample == 10000


@pytest.mark.parametrize("extra, reason", [
    (event(9900, "boundary"), "marked_discontinuity"),
    (event(11000, "boundary"), "marked_discontinuity"),
    (event(9890, "clicker_press"), "prior_report_or_clicker_in_window"),
    (event(14501, "depth_rating", depth="2"), "missing_ambiguous_or_invalid_depth"),
    (event(9920, "silent_probe_begin"), "block_boundary"),
    (event(9950, "standard_tone", "sapo_probe"), "conflicting_block"),
])
def test_excludes_contamination_or_discontinuity(extra, reason):
    result = manifest(report() + [extra])
    assert not result.windows
    assert result.exclusions[0].reason == reason


def test_missing_invalid_and_ambiguous_labels_are_not_imputed():
    for depth in ("0", "6", "n/a", "3.5", None):
        result = manifest(report(depth=depth))
        assert not result.windows
        assert result.exclusions[0].reason == "missing_ambiguous_or_invalid_depth"
    rows = report()[:2]
    assert manifest(rows).windows[0].confidence_status == "missing"
    rows.append(event(19500, "confidence_rating", confidence="9"))
    assert manifest(rows).windows[0].confidence_status == "invalid"
    rows.append(event(19501, "confidence_rating", confidence="4"))
    assert manifest(rows).windows[0].confidence_status == "ambiguous"
    assert manifest(report() + [event(11000, "confidence_rating", confidence="2")]).windows[0].confidence is None


def test_no_pairing_across_onsets_blocks_or_gaps():
    result = manifest([event(10000, "prompt_window_begin")] + report(30000))
    assert len(result.windows) == 1
    assert result.exclusions[0].reason == "missing_ambiguous_or_invalid_depth"
    rows = report()
    rows[1]["block"] = "sapo_probe"
    assert not manifest(rows).windows
    rows = report() + [event(15000, "boundary")]
    assert manifest(rows).windows[0].confidence_status == "invalid"
    assert manifest(report(50)).exclusions[0].reason == "insufficient_pre_window"
    assert manifest(report(block="silent_emerge")).exclusions[0].reason == "unsupported_or_mismatched_block"
    assert not manifest(report(block="pre_meditation")).windows


def test_unexpected_registration_delays_do_not_pair():
    rows = report()
    rows[1]["sample"] = "15000"
    rows[1]["onset"] = "30"
    assert manifest(rows).exclusions[0].reason == "unexpected_depth_timing"
    rows = report()
    rows[2]["sample"] = "20000"
    rows[2]["onset"] = "40"
    assert manifest(rows).windows[0].confidence_status == "invalid"


@pytest.mark.parametrize("changes", [
    {"sfreq": 250}, {"sfreq": True}, {"dataset_version": "1.0.2"}, {"participant": "../sub-1"},
    {"session": "1"}, {"n_samples": 0}, {"window_samples": 0}, {"guard_samples": -1},
])
def test_rejects_invalid_recording_declarations(changes):
    with pytest.raises(ValueError):
        manifest(report(), **changes)


def test_rejects_bad_samples_ambiguous_onsets_and_unbounded_input():
    for sample in ("n/a", "-1", "1.5", True, "50000"):
        with pytest.raises(ValueError):
            manifest([event(sample, "prompt_window_begin")])
    with pytest.raises(ValueError, match="simultaneous"):
        manifest(report() + [event(10000, "report_window_begin", "silent_emerge")])
    with pytest.raises(ValueError, match="limit"):
        manifest(event(i % 5000, "standard_tone") for i in range(MAX_EVENTS + 1))


@pytest.mark.parametrize("onset", [None, True, "n/a", "NaN", "Infinity", "-1", "20.001", "19.999", "5"])
def test_rejects_missing_nonfinite_or_disagreeing_event_clocks(onset):
    rows = report()
    rows[0]["onset"] = onset
    with pytest.raises(ValueError, match="onset"):
        manifest(rows)


def test_clock_accepts_unambiguous_subsample_rounding_for_all_event_types():
    rows = report()
    rows[0]["onset"] = "2.00004e1"  # 0.2 sample from sample 10000
    assert len(manifest(rows).windows) == 1
    rows[2]["onset"] = "38.5"  # confidence must use the same clock too
    with pytest.raises(ValueError, match="onset"):
        manifest(rows)


def test_simultaneous_depth_cannot_be_ignored_in_favor_of_later_rating():
    result = manifest(report() + [event(10000, "depth_rating", depth="5")])
    assert not result.windows
    assert result.exclusions[0].reason == "missing_ambiguous_or_invalid_depth"
    rows = report()
    rows[1] = event(10000, "depth_rating", depth="2")
    assert manifest(rows).exclusions[0].reason == "unexpected_depth_timing"


@pytest.mark.parametrize("kind", ["depth_rating", "confidence_rating", "prompt_window_end"])
def test_retrospective_lookback_cannot_include_a_previous_response(kind):
    result = manifest(report() + [event(9950, kind, depth="2", confidence="4")])
    assert not result.windows
    assert result.exclusions[0].reason == "prior_report_or_clicker_in_window"


def test_confidence_or_unrelated_fields_do_not_supply_a_missing_depth():
    rows = report()
    rows[1]["trial_type"] = "standard_tone"
    assert manifest(rows).exclusions[0].reason == "missing_ambiguous_or_invalid_depth"


def test_legacy_events_without_onset_keep_manifest_contract():
    rows = [{k: v for k, v in row.items() if k != "onset"} for row in report(depth="4")]
    result = manifest(rows)
    assert len(result.windows) == 1
    assert not result.exclusions
    assert result.windows[0].depth == 4
    assert result.clock_checked is False


def test_valid_onset_column_sets_clock_checked():
    result = manifest(report(depth="4"))
    assert len(result.windows) == 1
    assert result.clock_checked is True


def test_require_onset_rejects_events_omitting_onset_column():
    rows = [{k: v for k, v in row.items() if k != "onset"} for row in report(depth="4")]
    with pytest.raises(ValueError, match="onset"):
        manifest(rows, require_onset=True)


def test_require_onset_must_be_boolean():
    with pytest.raises(ValueError, match="boolean"):
        manifest(report(), require_onset="yes")


def test_mixed_onset_presence_is_rejected():
    rows = report(depth="4")
    del rows[1]["onset"]
    with pytest.raises(ValueError, match="onset"):
        manifest(rows)
    reversed_rows = [{k: v for k, v in row.items() if k != "onset"} for row in report(depth="4")]
    reversed_rows[1]["onset"] = str(int(reversed_rows[1]["sample"]) / 500)
    with pytest.raises(ValueError, match="onset"):
        manifest(reversed_rows)
