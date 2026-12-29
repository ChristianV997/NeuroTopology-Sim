"""Unit tests for the shared residual controls (sciencer_d/btc_icft/residual_controls.py)."""
from __future__ import annotations

import numpy as np
import pytest

from sciencer_d.btc_icft import residual_controls as rc


def _pairwise_auc(labels, scores):
    pos = [s for s, y in zip(scores, labels) if y == 1]
    neg = [s for s, y in zip(scores, labels) if y == 0]
    if not pos or not neg:
        return None
    wins = sum((p > n) + 0.5 * (p == n) for p in pos for n in neg)
    return wins / (len(pos) * len(neg))


def _two_blocks_with_both_labels():
    blocks = ["s1"] * 10 + ["s2"] * 10 + ["s3"] * 10 + ["s4"] * 10
    labels = [0, 0, 0, 0, 0, 1, 1, 1, 1, 1] * 4
    return labels, blocks


def test_rank_auc_matches_pairwise_definition_with_heavy_ties():
    rng = np.random.default_rng(3)
    labels = rng.integers(0, 2, size=80)
    scores = np.round(rng.random(80), 1)
    assert rc.rank_auc(labels, scores) == pytest.approx(_pairwise_auc(labels.tolist(), scores.tolist()))


def test_rank_auc_is_none_without_both_classes():
    assert rc.rank_auc([1, 1, 1], [0.1, 0.5, 0.9]) is None


def test_rank_auc_rejects_non_finite_scores():
    with pytest.raises(ValueError):
        rc.rank_auc([0, 1], [0.1, float("nan")])


def test_permutation_null_is_deterministic_for_a_seed():
    labels, blocks = _two_blocks_with_both_labels()
    m = [0.1 * (i % 5) for i in range(len(labels))]
    mt = [min(1.0, x + 0.05) for x in m]
    first = rc.within_block_label_permutation_null(labels, blocks, m, mt, n_permutations=200, seed=7)
    second = rc.within_block_label_permutation_null(labels, blocks, m, mt, n_permutations=200, seed=7)
    assert first == second


def test_permutation_null_detects_a_gain_that_labels_align_with():
    labels, blocks = _two_blocks_with_both_labels()
    m = [0.5] * len(labels)
    mt = [0.9 if y else 0.1 for y in labels]
    res = rc.within_block_label_permutation_null(labels, blocks, m, mt, n_permutations=200, seed=0)
    assert res["real_nulls_performed"] is True
    assert res["observed_delta_auc"] == pytest.approx(0.5)
    assert res["p_value"] <= 0.05
    assert res["nulls_passed"] is True


def test_permutation_null_cannot_pass_when_mt_equals_m():
    labels, blocks = _two_blocks_with_both_labels()
    scores = [((i * 37) % 11) / 10 for i in range(len(labels))]
    res = rc.within_block_label_permutation_null(labels, blocks, scores, list(scores), n_permutations=200, seed=1)
    assert res["observed_delta_auc"] == pytest.approx(0.0)
    assert res["p_value"] == pytest.approx(1.0)
    assert res["nulls_passed"] is False


def test_permutation_null_states_which_signal_space_nulls_it_does_not_perform():
    labels, blocks = _two_blocks_with_both_labels()
    res = rc.within_block_label_permutation_null(labels, blocks, [0.1] * 40, [0.2] * 40, n_permutations=10, seed=0)
    assert res["methods_not_performed"] == ["channel_shuffle", "time_reverse", "phase_randomization"]


def test_permutation_null_unavailable_without_within_block_variation():
    res = rc.within_block_label_permutation_null(
        [0, 0, 1, 1], ["a", "a", "b", "b"], [0.1, 0.2, 0.8, 0.9], [0.1, 0.2, 0.8, 0.9]
    )
    assert res["status"] == "unavailable_no_within_block_variation"
    assert res["real_nulls_performed"] is False
    assert res["nulls_passed"] is False


def test_permutation_null_unavailable_without_both_classes():
    res = rc.within_block_label_permutation_null(
        [1, 1, 1, 1], ["a", "a", "b", "b"], [0.1, 0.2, 0.8, 0.9], [0.1, 0.2, 0.8, 0.9]
    )
    assert res["status"] == "unavailable_insufficient_class_variation"
    assert res["nulls_passed"] is False


def test_permutation_null_rejects_mismatched_lengths_and_zero_permutations():
    with pytest.raises(ValueError):
        rc.within_block_label_permutation_null([0, 1], ["a"], [0.1, 0.2], [0.1, 0.2])
    labels, blocks = _two_blocks_with_both_labels()
    with pytest.raises(ValueError):
        rc.within_block_label_permutation_null(labels, blocks, [0.5] * 40, [0.5] * 40, n_permutations=0)


def test_single_component_scores_carry_the_full_model_weight():
    # A single component at a lighter weight than the full model would measure the weight, not the signal.
    scores = rc.single_component_scores([0.5, 0.5, 0.5], [0.0, 0.5, 1.0])
    assert rc.T_ABLATION_WEIGHT == pytest.approx(0.16)
    assert max(abs(s - 0.5) for s in scores) == pytest.approx(rc.T_ABLATION_WEIGHT / 2)


def test_single_component_scores_are_unchanged_for_a_constant_component():
    assert rc.single_component_scores([0.3, 0.6], [2.0, 2.0]) == pytest.approx([0.3, 0.6])


def _entry(auc, delta):
    return {"auc": auc, "delta_auc_vs_M": delta}


def test_ablation_criterion_passes_when_full_t_is_best_and_something_helps():
    entries = {
        "M_plus_q_net": _entry(0.70, 0.05),
        "M_plus_q_abs": _entry(0.66, 0.01),
        "M_plus_f_dress": _entry(0.65, 0.00),
        "M_plus_defect_density": _entry(0.64, -0.01),
        "M_plus_topology_quality": _entry(0.67, 0.02),
        "M_plus_all_T": _entry(0.72, 0.07),
    }
    assert rc.ablation_criterion(entries) is True


def test_ablation_criterion_fails_when_one_component_beats_full_t():
    entries = {"M_plus_q_net": _entry(0.80, 0.15), "M_plus_all_T": _entry(0.72, 0.07)}
    assert rc.ablation_criterion(entries) is False


def test_ablation_criterion_fails_when_nothing_improves_on_m():
    entries = {"M_plus_q_net": _entry(0.60, 0.0), "M_plus_all_T": _entry(0.60, 0.0)}
    assert rc.ablation_criterion(entries) is False


def test_ablation_criterion_fails_on_missing_or_unavailable_entries():
    assert rc.ablation_criterion({}) is False
    assert rc.ablation_criterion({"M_plus_all_T": _entry(None, None)}) is False
    assert rc.ablation_criterion({"M_plus_all_T": _entry(0.7, 0.1)}) is False


class _Row:
    def __init__(self, **fields):
        self.__dict__.update(fields)


def test_synthetic_provenance_is_flagged_and_real_provenance_is_not():
    mock = _Row(
        run_mode="mock",
        evidence_class="synthetic_circular_demonstration",
        signal_provenance="label_conditioned_toy_vector",
    )
    real = _Row(run_mode="real_csv", evidence_class="unmarked_csv_load", signal_provenance="real_or_fixture_csv")
    assert rc.is_synthetic_row(mock) is True
    assert rc.is_synthetic_row(real) is False
