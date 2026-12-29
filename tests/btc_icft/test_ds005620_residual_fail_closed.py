"""Fail-closed checks for the residual scorers (ds005620 and the two sibling scorers).

These tests pin the behaviour that stopped the old scorers from reporting
promotions: calibration is measured, a null is only reported when it was run,
ablations are computed rather than hard-coded, synthetic or mock input cannot be
promoted, and hand-set score weights block promotion until they are fitted out
of sample. Helper-level behaviour lives in test_residual_controls.py.
"""
from __future__ import annotations

import dataclasses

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
