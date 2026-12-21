"""Held-out discrimination, a permutation null, a rival pair, and an equivalent-rival null."""
from __future__ import annotations

from dataclasses import replace

from tools.neural_dynamics_benchmark.benchmark import run_benchmark, run_equivalent_rival_control


def test_candidates_are_separable_on_heldout_seeds(small_report):
    acc = small_report["heldout_accuracy_by_feature_family"]["all"]
    assert acc["heldout_seed/nominal"] >= 0.8  # in-distribution seeds


def test_heldout_params_and_perturbations_beat_the_permutation_null(small_report):
    acc = small_report["heldout_accuracy_by_feature_family"]["all"]
    null = acc["permutation_null"]
    assert acc["heldout_all"] > null["p95"] and null["p_value"] <= 0.05
    assert abs(null["mean"] - small_report["chance_accuracy"]) < 0.05  # the null itself sits at chance
    for key in ("noise_x3", "blur_mismatch", "dead_channels", "nominal"):
        assert f"heldout_params/{key}" in acc  # every perturbation was evaluated


def test_nonequivalent_rival_pair_is_separable(small_cfg):
    pair = run_benchmark(replace(small_cfg, generators=("cgl_field", "structured_noise"), n_permutations=20))
    acc = pair["heldout_accuracy_by_feature_family"]["all"]
    assert pair["chance_accuracy"] == 0.5 and acc["heldout_seed/nominal"] >= 0.8


def test_equivalent_rival_null_sits_at_chance(small_cfg):
    ctrl = run_equivalent_rival_control(small_cfg)
    assert ctrl["n"] == 32 and ctrl["chance_accuracy"] == 0.5
    assert 0.3 <= ctrl["loo_accuracy"] <= 0.7  # same generator, disjoint seed pools: no leak


def test_ablations_are_reported_but_not_used_to_select_features(small_report):
    res = small_report["heldout_accuracy_by_feature_family"]
    assert {"all_minus_winding", "all_minus_tda", "all_minus_tii"} <= set(res)
    assert "not selected" in small_report["ablation_note"]
    assert set(small_report["feature_families"]["all"]) == (
        set(small_report["feature_families"]["spatial"]) | set(small_report["feature_families"]["tii"])
    )
