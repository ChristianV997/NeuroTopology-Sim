"""Fail-closed checks for the residual scorers (ds005620 and the two sibling scorers).

These tests pin the behaviour that stopped the old scorers from reporting
promotions: calibration is measured, a null is only reported when it was run,
ablations are computed rather than hard-coded, synthetic or mock input cannot be
promoted, and hand-set score weights block promotion until they are fitted out
of sample. Helper-level behaviour lives in test_residual_controls.py.
"""
from __future__ import annotations

import csv
import dataclasses

import numpy as np
import pytest

from sciencer_d.btc_icft import residual_controls as rc
from sciencer_d.btc_icft.evaluation import ds005620_residual as residual
from sciencer_d.btc_icft.evaluation import eeg_signal_residual as eeg
from sciencer_d.btc_icft.level_m.ds005620_baseline import build_mock_ds005620_level_m_rows
from sciencer_d.btc_icft.level_t import ds005620_features as sibling_features

ABLATION_NAMES = [
    "M_only",
    "M_plus_q_net",
    "M_plus_q_abs",
    "M_plus_f_dress",
    "M_plus_defect_density",
    "M_plus_topology_quality",
    "M_plus_all_T",
]


def _as_real(rows):
    """Relabel rows as unmarked real CSV evidence, so only the scorer decides."""
    return [
        dataclasses.replace(
            r, run_mode="real_csv", evidence_class="unmarked_csv_load", signal_provenance="real_or_fixture_csv"
        )
        for r in rows
    ]


def _mock_joined():
    return residual.join_level_m_t_real_rows(
        build_mock_ds005620_level_m_rows(), residual.build_mock_ds005620_level_t_rows()
    )


def _real_joined():
    return _as_real(_mock_joined())


def _sibling_mock_joined():
    return sibling_features.join_level_m_and_t_rows(
        build_mock_ds005620_level_m_rows(), sibling_features.build_mock_ds005620_level_t_rows()
    )


def test_ece_is_measured_not_fixed_at_zero():
    # Every positive is predicted at 0.1, so the calibration error is about 0.9, never 0.
    assert residual._ece([1, 1, 1, 1], [0.1, 0.1, 0.1, 0.1]) == pytest.approx(0.9)


def test_empty_task_is_blocked_not_passed():
    result = residual.evaluate_mt_residual([], "awake_vs_sedated")
    assert result.promoted is False
    assert "no rows" in result.promotion_reason


def test_mock_rows_cannot_be_promoted():
    result = residual.evaluate_mt_residual(_mock_joined(), "awake_vs_sedated")
    assert result.promoted is False
    assert "synthetic or mock rows" in result.promotion_reason


def test_mock_rows_stay_blocked_even_if_weights_were_fitted(monkeypatch):
    monkeypatch.setattr(residual, "WEIGHTS_FITTED", True)
    result = residual.evaluate_mt_residual(_mock_joined(), "awake_vs_sedated")
    assert result.promoted is False
    assert "synthetic or mock rows" in result.promotion_reason


def test_hand_set_weights_block_promotion_even_with_real_provenance():
    result = residual.evaluate_mt_residual(_real_joined(), "awake_vs_sedated")
    assert result.promoted is False
    assert "not fitted out of sample" in result.promotion_reason


def test_null_report_is_a_within_subject_label_permutation():
    result = residual.evaluate_mt_residual(_real_joined(), "awake_vs_sedated")
    assert result.null_report["real_nulls_performed"] is True
    assert result.null_report["null_methods"] == ["within_block_label_permutation_delta_auc"]
    assert result.null_report["n_permutations"] == 500
    assert 0.0 < result.null_report["p_value"] <= 1.0


def test_ablations_are_computed_and_flag_follows_the_shared_criterion():
    entries = residual.evaluate_mt_residual(_real_joined(), "awake_vs_sedated").ablation_report
    for name in ABLATION_NAMES:
        assert entries[name]["auc"] is not None
    assert entries["ablations_passed"] == rc.ablation_criterion(entries)


def test_empty_ablation_input_is_not_passed():
    assert residual.evaluate_mt_residual([], "awake_vs_sedated").ablation_report["ablations_passed"] is False


def test_full_t_ablation_without_a_combined_model_keeps_promotion_blocked(monkeypatch):
    # This scorer's full-T model combines topology_quality only, so a passed ablation cannot stand in
    # for a test of combined T. Promotion stays blocked even with fitted weights.
    monkeypatch.setattr(residual, "WEIGHTS_FITTED", True)
    result = residual.evaluate_mt_residual(_real_joined(), "awake_vs_sedated")
    assert result.promoted is False
    assert "no combined T model" in result.promotion_reason


def test_sibling_null_report_is_a_real_permutation_test():
    report = sibling_features.build_null_report(_as_real(_sibling_mock_joined()), "awake_vs_sedated")
    assert report["real_nulls_performed"] is True
    assert report["null_methods"] == ["within_block_label_permutation_delta_auc"]


def test_sibling_mock_rows_stay_blocked_even_if_weights_were_fitted(monkeypatch):
    monkeypatch.setattr(sibling_features, "WEIGHTS_FITTED", True)
    result = sibling_features.evaluate_mt_residual(_sibling_mock_joined(), "awake_vs_sedated")
    assert result.promoted is False
    assert "synthetic or mock rows" in result.promotion_reason


# Sibling 1 (evaluation/eeg_signal_residual.py) has no subject_id; source_file is one recording per run,
# so it is the block the within-block null shuffles inside.


def _eeg_row(i, y, source_file, *, q=0.0, spectral=0.5):
    return eeg.EEGSignalMTJoinedRow(
        dataset_id="DS005620",
        row_id=f"r{i}",
        source_file=source_file,
        window_id=f"w{i}",
        window_start_s=float(i),
        window_end_s=float(i) + 1.0,
        sample_start=i * 10,
        sample_end=i * 10 + 10,
        n_channels=2,
        n_samples=10,
        sample_rate_hz=10.0,
        spectral_power_proxy=spectral,
        entropy_proxy=0.5,
        lzc_proxy=0.5,
        artifact_score_m=0.0,
        q_net=q,
        q_abs=q,
        f_dress=q,
        defect_density=q,
        topology_quality=q,
        y=y,
    )


def _eeg_rows(*, topology_signal=False):
    rows = []
    i = 0
    for f in range(4):
        for k in range(10):
            y = k % 2
            q = 0.2 + 0.6 * y if topology_signal else 0.0
            rows.append(_eeg_row(i, y, f"rec-{f}", q=q, spectral=0.1 * ((i * 7) % 10)))
            i += 1
    return rows


def test_eeg_signal_null_is_a_real_within_recording_permutation():
    report = eeg.build_signal_null_report(_eeg_rows(), {"explicit_targets_available": True, "delta_auc": 0.0})
    assert report["status"] == "available"
    assert report["real_nulls_performed"] is True
    assert report["null_methods"] == ["within_block_label_permutation_delta_auc"]


def test_eeg_signal_ablations_fail_when_no_component_improves_on_m():
    report = eeg.build_signal_ablation_report(_eeg_rows(), {"explicit_targets_available": True})
    assert report["ablation_entries"]["M_plus_all_T"]["status"] == "available"
    assert report["ablations_passed"] is False


def test_eeg_signal_promotion_blocked_when_full_t_omits_components(monkeypatch):
    # The full T model averages q_abs, f_dress and topology_quality. The ablations also test q_net and
    # defect_density alone, so "full >= best single" is not like-for-like until the full model covers them.
    monkeypatch.setattr(eeg, "_WEIGHTS_FITTED", True)
    result = eeg.evaluate_signal_mt_residual(_eeg_rows(topology_signal=True), "DS005620")
    assert result.promoted is False
    assert "full-T ablation omits q_net and defect_density" in result.promotion_reason


def test_eeg_signal_promotion_blocked_while_weights_unfitted():
    result = eeg.evaluate_signal_mt_residual(_eeg_rows(topology_signal=True), "DS005620")
    assert result.promoted is False
    assert "not fitted out of sample" in result.promotion_reason


def test_eeg_signal_null_and_ablations_score_the_model_the_metrics_report():
    rng = np.random.default_rng(1)
    for _ in range(25):
        rows = []
        for i in range(24):
            y = (i // 3) % 2
            q = 0.3 * y + 0.7 * rng.random()
            rows.append(_eeg_row(i, y, f"rec-{i % 3}", q=q, spectral=0.4 + 0.2 * rng.random()))
        result = eeg.evaluate_signal_mt_residual(rows, "DS005620")
        delta = result.metrics["delta_auc"]
        entries = result.ablation_report["ablation_entries"]
        assert result.null_report["observed_delta_auc"] == pytest.approx(delta, abs=2e-6)
        assert entries["M_plus_all_T"]["delta_auc_vs_M"] == pytest.approx(delta, abs=2e-6)
        assert entries["M_only"]["auc"] == pytest.approx(result.metrics["auc_m"], abs=2e-6)


def test_non_binary_labels_are_dropped_counted_and_block_promotion():
    rows = _real_joined()
    relabelled = [dataclasses.replace(r, y=2) if i % 4 == 0 else r for i, r in enumerate(rows)]
    result = residual.evaluate_mt_residual(relabelled, "awake_vs_sedated")
    dropped = sum(r.y == 2 for r in relabelled)
    assert dropped > 0
    assert result.label_report["n_non_binary_labels_dropped"] == dropped
    assert f"{dropped} rows with labels other than 0/1 dropped" in result.promotion_reason
    for auc in (result.metrics_m["auc"], result.metrics_mt["auc"]):
        assert auc is None or 0.0 <= auc <= 1.0


def test_eeg_signal_non_binary_labels_are_dropped_counted_and_block_promotion():
    rows = _eeg_rows(topology_signal=True)
    rows[0].y = 2
    result = eeg.evaluate_signal_mt_residual(rows, "DS005620")
    assert result.metrics["n_non_binary_labels_dropped"] == 1
    assert "1 rows with labels other than 0/1 dropped" in result.promotion_reason


@pytest.mark.parametrize("raw", ["0.9", "1.5", "abc", "nan", "inf"])
def test_eeg_signal_join_does_not_truncate_a_label_to_binary(raw):
    m, t = _eeg_csv_rows()
    m[0]["y"] = raw
    joined, _ = eeg.join_signal_m_t_rows(m, t)
    assert joined[0].y is None
    result = eeg.evaluate_signal_mt_residual(joined, "DS005620", m, t)
    assert result.metrics["n_non_binary_labels_dropped"] == 1


def _eeg_csv_rows(m_marks=None, t_marks=None):
    real = {"evidence_class": "mne_signal_block_conversion_unverified", "run_mode": "unverified"}
    m, t = [], []
    for i in range(8):
        key = {
            "dataset_id": "DS005620", "row_id": f"r{i}", "source_file": f"rec-{i % 2}", "window_id": f"w{i}",
            "window_start_s": str(i), "window_end_s": str(i + 1), "sample_start": str(i * 10),
            "sample_end": str(i * 10 + 10), "n_channels": "2", "n_samples": "10", "sample_rate_hz": "10",
        }
        m.append({**key, "spectral_power_proxy": "0.5", "entropy_proxy": "0.5", "lzc_proxy": "0.5",
                  "artifact_score": "0", "feature_status": "ok", "y": str((i // 2) % 2),
                  **(real if m_marks is None else m_marks)})
        t.append({**key, "q_net": "0.1", "q_abs": "0.2", "f_dress": "0.1", "defect_density": "0.1",
                  "n_triangles": "4", "n_valid_triangles": "3", "topology_quality": "0.7", "topology_status": "ok",
                  "metric_kind": "channel_mean_correlation_proxy", **(real if t_marks is None else t_marks)})
    return m, t


@pytest.mark.parametrize(
    "m_marks,t_marks,blocked",
    [
        (None, None, False),
        (None, {"evidence_class": "mock_mne_signal_block_conversion", "run_mode": "mock"}, True),
        (None, {"metric_kind": "mock_label_conditioned_topology_scaffold"}, True),
        (None, {"evidence_class": "", "run_mode": ""}, True),
        ({"evidence_class": "mock_mne_signal_block_conversion", "run_mode": "mock"}, None, True),
        ({}, {}, True),
    ],
)
def test_eeg_signal_provenance_of_both_sides_reaches_the_gate(m_marks, t_marks, blocked):
    m, t = _eeg_csv_rows(m_marks, t_marks)
    joined, _ = eeg.join_signal_m_t_rows(m, t)
    result = eeg.evaluate_signal_mt_residual(joined, "DS005620", m, t)
    assert result.promoted is False
    assert ("synthetic or mock rows" in result.promotion_reason) is blocked


def test_mock_t_rows_joined_to_real_marked_m_rows_are_blocked():
    m = _as_real(build_mock_ds005620_level_m_rows())
    rows = residual.join_level_m_t_real_rows(m, residual.build_mock_ds005620_level_t_rows())
    assert all(rc.is_synthetic_row(r) for r in rows)
    assert "synthetic or mock rows" in residual.evaluate_mt_residual(rows, "awake_vs_sedated").promotion_reason


def test_sibling_join_keeps_the_provenance_of_both_sides():
    # The T fields used to overwrite the M fields, so mock M rows took the T rows' marks.
    t = [
        dataclasses.replace(r, metric_kind="winding", evidence_class="unmarked_csv_load", run_mode="real_csv")
        for r in sibling_features.build_mock_ds005620_level_t_rows()
    ]
    mock_m = [
        dataclasses.replace(r, signal_provenance="real_or_fixture_csv") for r in build_mock_ds005620_level_m_rows()
    ]
    assert all(rc.is_synthetic_row(r) for r in sibling_features.join_level_m_and_t_rows(mock_m, t))
    real_m = _as_real(build_mock_ds005620_level_m_rows())
    assert not any(rc.is_synthetic_row(r) for r in sibling_features.join_level_m_and_t_rows(real_m, t))


def _write_csv(path, rows):
    with path.open("w", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
    return str(path)


def _csv_pair(tmp_path, m_extra, t_extra):
    m_rows, t_rows = [], []
    for r in build_mock_ds005620_level_m_rows():
        d = dataclasses.asdict(r)
        for key in ("signal_provenance", "evidence_class", "run_mode"):
            d.pop(key)
        m_rows.append({**d, "session_id": "ses-01", "run_id": "run-01", "window_id": f"win-{r.row_id}", **m_extra})
    for r in residual.build_mock_ds005620_level_t_rows():
        t_rows.append({k: getattr(r, k) for k in residual.T_REQUIRED_COLUMNS} | t_extra)
    return residual.join_level_m_t_real_rows(
        residual.load_level_m_real_features(_write_csv(tmp_path / "m.csv", m_rows)),
        residual.load_level_t_real_features(_write_csv(tmp_path / "t.csv", t_rows)),
    )


@pytest.mark.parametrize(
    "m_extra,t_extra,flagged",
    [
        ({"source_file": "bids/sub-01_eeg.edf"}, {"null_method": "real_none"}, False),
        ({"source_file": "bids/sub-01_eeg.edf"}, {"null_method": "fixture_none"}, True),
        ({"source_file": "mock/sub-01_eeg.edf"}, {"null_method": "real_none"}, True),
        ({"warnings": "['fixture-derived Level M features; not real EEG signal extraction']"}, {}, True),
        ({}, {"run_mode": "mock"}, True),
    ],
)
def test_csv_rows_from_fixture_builders_are_flagged_and_real_ones_are_not(tmp_path, m_extra, t_extra, flagged):
    rows = _csv_pair(tmp_path, m_extra, t_extra)
    assert {rc.is_synthetic_row(r) for r in rows} == {flagged}


def test_every_scorer_blocks_when_run_level_correlation_is_not_controlled():
    reasons = [
        residual.evaluate_mt_residual(_real_joined(), "awake_vs_sedated"),
        sibling_features.evaluate_mt_residual(_sibling_mock_joined(), "awake_vs_sedated"),
        eeg.evaluate_signal_mt_residual(_eeg_rows(topology_signal=True), "DS005620"),
    ]
    for result in reasons:
        assert result.null_report["run_level_correlation_controlled"] is False
        assert result.null_report["nulls_passed"] is False
        assert "run-level correlation" in result.promotion_reason


def test_scorer_uses_run_ids_when_labels_are_constant_within_a_run():
    base = _real_joined()[0]
    rows = [
        dataclasses.replace(
            base, row_id=f"{s}-{r}-{w}", subject_id=f"s{s}", session_id="ses-01", run_id=f"run-{r}", window_id=str(w),
            y=r % 2, topology_quality=0.9 if r % 2 else 0.1,
        )
        for s in range(6) for r in range(4) for w in range(3)
    ]
    report = residual.evaluate_mt_residual(rows, "awake_vs_sedated").null_report
    assert report["run_level_correlation_controlled"] is True
    assert report["nulls_passed"] is True
    blank = [dataclasses.replace(r, run_id="") for r in rows]
    assert residual.evaluate_mt_residual(blank, "awake_vs_sedated").null_report["nulls_passed"] is False


def test_csv_provenance_column_left_blank_is_not_filled_with_the_unmarked_default(tmp_path):
    assert all(rc.is_synthetic_row(r) for r in _csv_pair(tmp_path, {"run_mode": ""}, {}))
    assert all(rc.is_synthetic_row(r) for r in _csv_pair(tmp_path, {}, {"evidence_class": ""}))
