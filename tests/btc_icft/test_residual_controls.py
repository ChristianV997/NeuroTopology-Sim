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


# --- exact ties in the permutation p-value -------------------------------------------------


def _exact_p_value(labels, blocks, m, mt, *, n_permutations, seed):
    """The same permutation stream, counted with integer win totals instead of float AUCs."""

    def wins(y, s):
        pos = [a for a, k in zip(s, y) if k == 1]
        neg = [a for a, k in zip(s, y) if k == 0]
        return sum(2 * (p > n) + (p == n) for p in pos for n in neg)

    y = np.asarray(labels)
    blk = np.asarray(blocks)
    varying = [i for i in (np.flatnonzero(blk == b) for b in np.unique(blk)) if len(np.unique(y[i])) > 1]
    rng = np.random.default_rng(seed)
    observed = wins(y, mt) - wins(y, m)
    count = 0
    for _ in range(n_permutations):
        perm = y.copy()
        for idx in varying:
            perm[idx] = rng.permutation(y[idx])
        count += (wins(perm, mt) - wins(perm, m)) >= observed
    return (1 + count) / (1 + n_permutations)


def test_permutation_p_value_counts_exact_ties_despite_float_noise():
    rng = np.random.default_rng(5)
    for _ in range(120):
        n_blocks, size = int(rng.integers(1, 4)), int(rng.integers(4, 9))
        blocks = np.repeat(np.arange(n_blocks), size)
        labels = np.concatenate(
            [rng.permutation([0, 1] + list(rng.integers(0, 2, size - 2))) for _ in range(n_blocks)]
        )
        m = np.round(rng.random(n_blocks * size), 1)
        mt = np.round(m + 0.5 * labels * rng.random(n_blocks * size), 1)
        res = rc.within_block_label_permutation_null(labels, blocks, m, mt, n_permutations=200, seed=0)
        exact = _exact_p_value(labels, blocks, m, mt, n_permutations=200, seed=0)
        assert res["p_value"] == pytest.approx(exact)
        assert res["nulls_passed"] == (exact <= 0.05)


# --- labels other than 0/1 -----------------------------------------------------------------


@pytest.mark.parametrize("labels", [[0, 1, 2, 2], [0, 1, -1, 1], [0.9, 1.0, 0.0, 1.0], [0, 1, float("nan"), 1]])
def test_rank_auc_and_null_refuse_non_binary_labels(labels):
    scores = [0.9, 0.95, 0.1, 0.2]
    with pytest.raises(ValueError, match="0 or 1"):
        rc.rank_auc(labels, scores)
    with pytest.raises(ValueError, match="0 or 1"):
        rc.within_block_label_permutation_null(labels, ["a"] * 4, scores, scores)


# --- provenance ----------------------------------------------------------------------------


def _marked(**changes):
    fields = dict(run_mode="real_csv", evidence_class="unmarked_csv_load", signal_provenance="real_or_fixture_csv")
    fields.update(changes)
    return _Row(**fields)


@pytest.mark.parametrize(
    "value",
    ["scaffold", "level_t_signal_proxy_scaffold", "simulated", "simulation", "demo", "dry_run", "dry-run", "Dry Run",
     "offline_fixture", "fixture_none", "toy", "MOCK"],
)
@pytest.mark.parametrize("field", ["run_mode", "evidence_class", "signal_provenance", "metric_kind", "t_run_mode"])
def test_synthetic_markers_are_flagged_in_every_provenance_field(field, value):
    assert rc.is_synthetic_row(_marked(**{field: value})) is True


@pytest.mark.parametrize("blank", ["", "  ", None, "None", "nan"])
def test_blank_provenance_is_flagged(blank):
    assert rc.is_synthetic_row(_marked(run_mode=blank)) is True
    assert rc.is_synthetic_row(_marked(t_evidence_class=blank)) is True


def test_row_without_any_provenance_field_is_flagged():
    assert rc.is_synthetic_row(_Row()) is True


def test_provenance_written_by_the_real_builders_is_not_flagged():
    # CSV loader defaults, the MNE adapter's live extract, and the canonical block conversion.
    assert rc.is_synthetic_row(_marked()) is False
    assert rc.is_synthetic_row(
        _Row(run_mode="mne_extract", evidence_class="mne_local_file_extract", metric_kind="mne_signal_window")
    ) is False
    assert rc.is_synthetic_row(
        _Row(
            run_mode="unverified",
            evidence_class="mne_signal_block_conversion_unverified",
            t_run_mode="unverified",
            t_evidence_class="mne_signal_block_conversion_unverified",
            t_metric_kind="channel_mean_correlation_proxy",
        )
    ) is False


# --- run-level correlation -----------------------------------------------------------------


def _run_correlated_sample(seed, *, n_subjects=6, n_runs=4, n_windows=10, rho=0.7):
    """No label effect at all: T is noise that is shared within a run."""
    g = np.random.default_rng(seed)
    y, blocks, runs, mt = [], [], [], []
    for s in range(n_subjects):
        run_labels = g.permutation([0, 1] * (n_runs // 2))
        for r in range(n_runs):
            shared = g.normal()
            for _ in range(n_windows):
                y.append(int(run_labels[r]))
                blocks.append(f"s{s}")
                runs.append(f"run-{r}")
                mt.append(rho * shared + (1 - rho**2) ** 0.5 * g.normal())
    return y, blocks, runs, g.normal(size=len(y)), mt


def test_run_level_null_holds_the_false_pass_rate_when_windows_share_a_run():
    naive = controlled = 0
    n = 150
    for seed in range(n):
        y, blocks, runs, m, mt = _run_correlated_sample(seed)
        naive += rc.within_block_label_permutation_null(y, blocks, m, mt, n_permutations=99)["nulls_passed"]
        controlled += rc.within_block_label_permutation_null(y, blocks, m, mt, runs=runs, n_permutations=99)[
            "nulls_passed"
        ]
    assert naive / n > 0.12  # the problem being fixed
    assert controlled / n <= 0.09  # 0.05 plus sampling error


def test_run_level_null_never_passes_where_the_window_level_null_fails():
    for seed in range(40):
        y, blocks, runs, m, mt = _run_correlated_sample(seed, n_subjects=3)
        window = rc.within_block_label_permutation_null(y, blocks, m, mt, n_permutations=99)
        both = rc.within_block_label_permutation_null(y, blocks, m, mt, runs=runs, n_permutations=99)
        assert both["p_value"] >= window["p_value"]
        assert window["nulls_passed"] or not both["nulls_passed"]
        assert both["run_level_correlation_controlled"] is True
        assert both["null_methods"] == [rc.NULL_METHOD, rc.RUN_NULL_METHOD]


def test_run_level_null_still_detects_a_gain_that_holds_across_runs():
    y, blocks, runs, m, _ = _run_correlated_sample(0)
    res = rc.within_block_label_permutation_null(y, blocks, m, [0.9 if k else 0.1 for k in y], runs=runs)
    assert res["nulls_passed"] is True


@pytest.mark.parametrize("runs", [["r1"] * 40, [None] * 40, [""] * 40, (["r1"] * 5 + ["r2"] * 4 + [None]) * 4])
def test_null_cannot_pass_when_runs_are_mixed_or_unidentified(runs):
    labels, blocks = _two_blocks_with_both_labels()
    mt = [0.9 if y else 0.1 for y in labels]
    res = rc.within_block_label_permutation_null(labels, blocks, [0.5] * 40, mt, runs=runs, n_permutations=200)
    assert res["p_value"] <= 0.05
    assert res["real_nulls_performed"] is True
    assert res["run_level_correlation_controlled"] is False
    assert res["nulls_passed"] is False
    assert any("run" in text for text in res["limitations"])


def test_null_without_run_ids_states_the_limitation():
    labels, blocks = _two_blocks_with_both_labels()
    res = rc.within_block_label_permutation_null(labels, blocks, [0.1] * 40, [0.2] * 40, n_permutations=10)
    assert res["run_level_correlation_controlled"] is False
    assert any("run" in text for text in res["limitations"])


def _all_variants(**overrides):
    entries = {name: _entry(0.60, 0.01) for name in rc.TOPOLOGY_VARIANTS}
    entries["M_plus_all_T"] = _entry(0.72, 0.07)
    entries.update(overrides)
    return entries


@pytest.mark.parametrize("bad", [_entry(None, None), _entry(float("nan"), 0.0), {}, None])
def test_ablation_criterion_fails_when_any_expected_variant_is_unusable(bad):
    for name in rc.TOPOLOGY_VARIANTS:
        assert rc.ablation_criterion(_all_variants(**{name: bad})) is False


def test_ablation_criterion_fails_when_an_expected_variant_is_absent():
    entries = _all_variants()
    del entries["M_plus_q_abs"]
    assert rc.ablation_criterion(entries) is False


def test_ablation_criterion_fails_when_the_full_model_auc_is_not_a_number():
    assert rc.ablation_criterion(_all_variants(M_plus_all_T=_entry(float("nan"), 0.07))) is False


def test_ablation_criterion_accepts_a_scorer_that_declares_fewer_variants():
    names = ("M_plus_q_net", "M_plus_q_abs")
    entries = {name: _entry(0.60, 0.01) for name in names}
    entries["M_plus_all_T"] = _entry(0.72, 0.07)
    assert rc.ablation_criterion(entries, names) is True
    assert rc.ablation_criterion(entries) is False
