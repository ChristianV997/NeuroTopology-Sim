import math
import random

import pytest

from tools.rival_identifiability.models import (
    binary_log_probability, binary_logit, equivalent_logits, probabilities, softmax,
)
from tools.rival_identifiability.minimax import (
    Policy, minimax_separation, observational_classes, same_policy,
)
from tools.rival_identifiability.nested import (
    Choice, Predictor, _log_score, classify_interval, evaluate_nested, fit_nested, simulate,
)
from tools.rival_identifiability.benchmark import (
    Trial, decide, fit, generate, log_likelihood, run_benchmark,
)


@pytest.mark.parametrize("logit", [-1000.0, -100.0, 0.0, 100.0, 1000.0])
@pytest.mark.parametrize("choice", [0, 1])
def test_binary_log_probability_matches_analytic_signed_logit(logit, choice):
    signed = logit if choice else -logit
    expected = (-math.log1p(math.exp(-signed)) if signed >= 0
                else signed - math.log1p(math.exp(signed)))
    assert binary_log_probability(logit, choice) == pytest.approx(expected, rel=1e-14, abs=0)
    # At +100 the ordinary probability rounds to 1; the opposite choice
    # must still have log probability near -100, not a floor or -inf.
    if abs(logit) >= 100 and signed < 0:
        assert binary_log_probability(logit, choice) == pytest.approx(-abs(logit))


@pytest.mark.parametrize("logit", [-100.0, 100.0])
@pytest.mark.parametrize("choice", [0, 1])
def test_lapse_mixture_matches_analytic_probability(logit, choice):
    signed = logit if choice else -logit
    logistic = (1 / (1 + math.exp(-signed)) if signed >= 0
                else math.exp(signed) / (1 + math.exp(signed)))
    assert binary_log_probability(logit, choice, 0.02) == pytest.approx(
        math.log(0.98 * logistic + 0.01), rel=1e-14)


@pytest.mark.parametrize("logit", [-100.0, 100.0, -1000.0, 1000.0])
def test_both_likelihood_paths_score_rare_choices_without_clipping(logit):
    choice = 0 if logit > 0 else 1
    expected = -abs(logit) - math.log1p(math.exp(-abs(logit)))
    legacy = Trial((0, logit), (0, 0), choice, "train")
    nested = Choice("p", "train", logit, 0, 0, choice)
    assert log_likelihood([legacy], "reward_rl", 1, 0, 0) == pytest.approx(expected)
    assert _log_score(nested, Predictor(1, 0, 0, 0, 0)) == pytest.approx(expected)
    assert log_likelihood([legacy], "reward_rl", 1, 0, 0.02) == pytest.approx(math.log(0.01))
    assert _log_score(nested, Predictor(1, 0, 0, 0, 0.02)) == pytest.approx(math.log(0.01))


def test_binary_contrasts_cancel_common_feature_offsets():
    value, info = (1e100, 1e100), (0.0, 100.0)
    assert binary_logit(value, info, model="ai", beta=1, weight=1) == 100
    assert probabilities(value, info, model="ai", weight=1)[0] == pytest.approx(math.exp(-100))
    assert binary_logit((0, 100), (1e308, -1e308), model="reward_rl", weight=2) == 100


def test_binary_cross_feature_cancellation_matches_exact_witness():
    # The exact contrast is one, although separately rounded feature
    # differences would cancel to zero. Powers of two make the rival's
    # matching temperature exact in binary64.
    large = 2.0**70
    value, info = (0.0, large), (large, 1.0)
    ai = Policy("ai", 1.0, 1.0, 0.0)
    reward = Policy("reward_rl", 2.0**-70, 0.0, 0.0)
    assert binary_logit(value, info, model="ai", weight=1) == 1
    assert probabilities(value, info, model="ai", weight=1) == pytest.approx(
        probabilities((0, 1), (0, 0), model="ai", weight=1))
    assert probabilities(value, info, model="ai", weight=1) == probabilities(
        value, info, model="reward_rl", beta=reward.beta)
    result = minimax_separation([(value, info)], [ai], [reward])
    assert result.exact_zero_witness == (ai, reward)
    assert result.grid_distance_estimate == 0


@pytest.mark.parametrize("offset", [1e20, -1e20, 1e308, -1e308])
def test_multi_action_common_feature_offset_preserves_contrasts(offset):
    info = (0.0, 1.0, 2.0)
    expected = probabilities((0, 0, 0), info, model="ai", weight=1)
    actual = probabilities((offset, offset, offset), info, model="ai", weight=1)
    assert actual == expected
    assert actual == pytest.approx(softmax((0, 1, 2)))
    assert actual[0] < actual[1] < actual[2]


def test_extreme_intermediates_do_not_overflow_or_break_equivalence():
    # The unscaled contrast exceeds binary64, but the scaled result is finite.
    assert binary_logit((-1e308, 1e308), (0, 0), model="reward_rl",
                        beta=1e-308) == pytest.approx(2)
    # Opposing extreme feature differences cancel without overflow.
    assert binary_logit((-1e308, 1e308), (1e308, -1e308),
                        model="ai", weight=1) == 0
    # Even the weighted common terms overflow in float arithmetic.
    assert binary_logit((0, 1), (1e308, 1e308), model="ai", weight=1e308) == 1
    assert probabilities((-1e308, 1e308, 0), (1e308, -1e308, 0),
                         model="ai", weight=1) == pytest.approx((1/3, 1/3, 1/3))
    assert probabilities((0, 0, 0), (-1e308, 0, 1e308), model="ai",
                         beta=1e308, weight=1e308) == (0, 0, 1)
    # A binary log score needs a representable logit; never silently wrap it.
    with pytest.raises(ValueError, match="finite binary logit"):
        binary_logit((-1e308, 1e308), (0, 0), model="reward_rl")
    assert probabilities((-1e308, 1e308), (0, 0), model="reward_rl") == (0, 1)


@pytest.mark.parametrize("logit,choice,lapse", [
    (float("inf"), 1, 0), (float("nan"), 1, 0), (1, 2, 0),
    (1, True, 0), (1, 1, -0.1), (1, 1, 1), (1, 1, float("nan")),
])
def test_binary_log_probability_rejects_invalid_inputs(logit, choice, lapse):
    with pytest.raises(ValueError):
        binary_log_probability(logit, choice, lapse)


@pytest.mark.parametrize("offset", [1e20, -1e20, 1e308, -1e308])
def test_common_offset_does_not_destroy_probability_differences(offset):
    baseline = probabilities([0.0, 1.0], [0.0, 0.0], model="ai", offset=0.0)
    shifted = probabilities([0.0, 1.0], [0.0, 0.0], model="ai", offset=offset)
    assert shifted == baseline
    assert shifted[0] < shifted[1]


def test_equivalent_identical_extreme_finite_logits():
    logits = [1e308, -1e308]
    assert equivalent_logits(logits, logits)


def test_equivalent_large_finite_vectors_with_common_offset():
    a = [-1e308, 1e308]
    b = [-9e307, 1.1e308]
    assert all(math.isfinite(x) for x in (*a, *b))
    assert equivalent_logits(a, b)
    assert equivalent_logits([-1e308, -1e308], [1e308, 1e308])
    assert not equivalent_logits(a, [-9e307, 1.2e308])


@pytest.mark.parametrize(
    "tolerance",
    [
        float("nan"), float("inf"), -float("inf"), True, False, -1.0,
        "1", None, 10**1000,
    ],
)
def test_equivalent_logits_rejects_invalid_tolerance(tolerance):
    with pytest.raises(ValueError):
        equivalent_logits([0.0, 1.0], [2.0, 3.0], tolerance=tolerance)


def test_equivalent_logits_supports_large_representable_integer_tolerance():
    assert equivalent_logits([0.0, 1.0], [0.0, 2.0], tolerance=1)
    assert equivalent_logits([0.0, 1.0], [0.0, 2.0], tolerance=10**300)


@pytest.mark.parametrize(
    "tolerance",
    [
        float("nan"), float("inf"), -float("inf"), True, False, -1.0,
        "1", None, 10**1000,
    ],
)
def test_decide_rejects_invalid_tolerance(tolerance):
    with pytest.raises(ValueError):
        decide({"ai": 0.0, "reward_rl": -0.5}, tol=tolerance)


def test_common_logit_offset_cancels():
    assert softmax([2, -1, 0]) == pytest.approx(softmax([102, 99, 100]))
    assert equivalent_logits([2, -1, 0], [102, 99, 100])
    assert not equivalent_logits([2, -1, 0], [102, 99, 101])


@pytest.mark.parametrize("beta,weight,offset", [(0.5, 0, 0), (2, 1, 4), (4, 2, -7)])
def test_ai_information_rl_exact_equivalence(beta, weight, offset):
    args = dict(beta=beta, weight=weight, offset=offset)
    a = probabilities([0, 1, -1], [1, 0, 2], model="ai", **args)
    b = probabilities([0, 1, -1], [1, 0, 2], model="information_rl", **args)
    assert a == b


def test_value_only_ignores_information():
    args = dict(model="reward_rl", beta=2)
    assert probabilities([0, 1], [1, 0], **args) == probabilities([0, 1], [0, 5], **args)


def test_ties_abstain():
    assert decide({"ai": -2, "information_rl": -2, "reward_rl": -3}) == "ABSTAIN"
    assert decide({"ai": -2, "reward_rl": -3}) == "ai"


def test_structural_alias_abstains_even_with_unequal_scores():
    assert decide({"ai": -1, "information_rl": -2, "reward_rl": -3}) == "ABSTAIN"
    assert decide({"ai": -2, "information_rl": -3, "reward_rl": -1}) == "reward_rl"


def test_fitted_nested_policy_alias_abstains():
    ai = Policy("ai", 2, 0, 0.02)
    reward = Policy("reward_rl", 2, 5, 0.02)
    assert same_policy(ai, reward)
    assert not same_policy(ai, Policy("reward_rl", 2, 0, 0.1))
    assert not same_policy(Policy("ai", 2, 1, 0.02), reward)
    assert decide({"ai": -2, "reward_rl": -1},
                  equivalent_pairs=(("ai", "reward_rl"),)) == "ABSTAIN"


def test_observational_classes_depend_on_design_not_model_names():
    policies = [Policy("ai", 1, 1, 0.02), Policy("reward_rl", 2, 0, 0.02),
                Policy("information_rl", 1, 1, 0.02), Policy("reward_rl", 2, 0, 0.1)]
    train = [((0, 1), (0, 1)), ((4, 5), (8, 9))]
    transfer = [((0, 1), (0, -1))]
    assert observational_classes(train, policies) == ((0, 1, 2), (3,))
    assert observational_classes(train + transfer, policies) == ((0, 2), (1,), (3,))
    assert observational_classes([((1, 1), (2, 2))], policies) == ((0, 1, 2, 3),)
    with pytest.raises(ValueError):
        observational_classes([], policies)


@pytest.mark.parametrize("low,high,expected", [
    (0.02, 0.04, "INCREMENTAL_PREDICTION"),
    (-0.04, -0.02, "REWARD_PREDICTS_BETTER"),
    (-0.005, 0.006, "ABSTAIN_PRACTICAL_TIE"),
    (-0.02, 0.03, "ABSTAIN_UNCERTAIN"),
    (0.005, 0.04, "ABSTAIN_UNCERTAIN"),
])
def test_practical_margin_requires_interval_evidence(low, high, expected):
    assert classify_interval(low, high, 0.01) == expected


def test_nested_reward_is_exact_zero_weight_and_uses_shared_nuisance():
    row = Choice("p", "train", 0.7, -2, 0.4, 1)
    p = Predictor(2, 0, 0.75, -0.5, 0.04)
    assert p.probability(row) == p.probability(Choice("p", "train", 0.7, 5, 0.4, 0))
    rng = random.Random(5)
    train = simulate(rng, prefix="a", context="train", participants=6, trials=8, information_weight=0)
    reward, info = fit_nested(train)
    assert reward.weight == 0 and info.weight >= 0


def test_nested_heldout_increment_and_no_participant_leakage():
    # Balanced sides, 9/10 choices follow the information cue; value and
    # nuisance are uninformative. Repeat within people, not independent trials.
    def rows(prefix, context, n):
        return [Choice(f"{prefix}{p}", context, 0, sign, 0, int((sign > 0) != (j == 0)))
                for p in range(n) for sign in (-1, 1) for j in range(10)]
    train, test = rows("a", "train", 8), rows("b", "transfer", 8)
    result = evaluate_nested(train, test, bootstrap=200, seed=7)
    assert result["reward_policy"]["weight"] == 0
    assert result["decision"] == "INCREMENTAL_PREDICTION"
    assert result["participant_bootstrap_95_ci"][0] > result["margin_nats_per_trial"]
    changed = [Choice(r.participant, r.context, r.value, r.information, r.nuisance, 1 - r.choice) for r in test]
    assert evaluate_nested(train, changed, bootstrap=200)["information_policy"] == result["information_policy"]
    with pytest.raises(ValueError, match="disjoint"):
        evaluate_nested(train, rows("a", "transfer", 8), bootstrap=200)
    with pytest.raises(ValueError, match="train context"):
        fit_nested(test)


def test_simulated_nuisance_and_group_bootstrap_are_reproducible():
    rng = random.Random(42)
    train = simulate(rng, prefix="train", context="train", participants=8, trials=12, information_weight=0)
    test = simulate(rng, prefix="test", context="transfer", participants=8, trials=12, information_weight=0)
    a = evaluate_nested(train, test, seed=1, bootstrap=200)
    assert a == evaluate_nested(train, test, seed=1, bootstrap=200)
    assert a["test_participants"] == 8 and a["scientific_pass"] is False
    assert a["decision"] in {"ABSTAIN_PRACTICAL_TIE", "ABSTAIN_UNCERTAIN", "REWARD_PREDICTS_BETTER", "INCREMENTAL_PREDICTION"}


def test_participant_whitespace_cannot_cross_split_or_inflate_counts():
    train = [Choice("  subject-0\t", "train", 1, 0, 0, 1)]
    test = [Choice(f"subject-{i}", "transfer", 1, 0, 0, 1) for i in range(5)]
    with pytest.raises(ValueError, match="disjoint"):
        evaluate_nested(train, test, bootstrap=100)
    train = [Choice("train", "train", 1, 0, 0, 1)]
    test.append(Choice(" subject-0 ", "transfer", -1, 0, 0, 0))
    result = evaluate_nested(train, test, bootstrap=100)
    assert result["test_participants"] == 5
    with pytest.raises(ValueError, match="participant identity"):
        fit_nested([Choice(" \t ", "train", 1, 0, 0, 1)])


def test_nested_bootstrap_is_invariant_to_row_and_participant_order():
    rng = random.Random(93)
    train = simulate(rng, prefix="a", context="train", participants=7, trials=7, information_weight=1)
    test = simulate(rng, prefix="b", context="transfer", participants=9, trials=7, information_weight=1)
    expected = evaluate_nested(train, test, seed=37, bootstrap=200)
    rng.shuffle(train)
    rng.shuffle(test)
    assert evaluate_nested(train, test, seed=37, bootstrap=200) == expected


@pytest.mark.parametrize("information", [(0, 0), (3, 3)])
def test_legacy_fit_prefers_zero_weight_on_uninformative_training(information):
    rows = [Trial((0, v), information, choice, "train")
            for v in (-1, 1) for choice in (0, 1, 1)]
    beta, weight, lapse = fit(rows, "ai")
    assert weight == 0
    assert fit(list(reversed(rows)), "ai") == (beta, weight, lapse)
    assert fit([Trial((0, 0), information, c, "train") for c in (0, 1)], "ai") == (0.5, 0, 0)


def test_uniform_policies_with_different_lapses_have_exact_zero_witness():
    left = Policy("ai", 1, 1, 0.02)
    right = Policy("reward_rl", 4, 0, 0.1)
    design = [((2, 2), (3, 3)), ((0, 1), (1, 0))]
    # The second context is uniform only for the left policy, so not a match.
    assert minimax_separation(design, [left], [right]).exact_zero_witness is None
    uniform = [((2, 2), (3, 3)), ((0, 0), (1, 1))]
    result = minimax_separation(uniform, [left], [right])
    assert result.grid_distance_estimate == 0
    assert result.exact_zero_witness == (left, right)
    assert observational_classes(uniform, [left, right]) == ((0, 1),)


def test_grid_finds_alias_and_nested_reward_overlap():
    design = [((0, 1), (0, -1)), ((4, 2), (7, 8))]
    ai = Policy("ai", 2, 0, 0.1)
    info = Policy("information_rl", 2, 0, 0.1)
    reward = Policy("reward_rl", 2, 9, 0.1)
    for rival in (info, reward):
        result = minimax_separation(design, [ai], [rival])
        assert result.grid_distance_estimate == 0
        assert result.exact_zero_witness == (ai, rival)


def test_nuisance_confound_and_transfer_breaks_sampled_match():
    ai = Policy("ai", 1, 1, 0.02)
    reward = Policy("reward_rl", 2, 0, 0.02)
    train = [((0, 1), (0, 1))]
    transfer = [((0, 1), (0, -1))]
    assert minimax_separation(train, [ai], [reward]).exact_zero_witness == (ai, reward)
    result = minimax_separation(train + transfer, [ai], [reward])
    assert result.grid_distance_estimate > 0
    assert result.exact_zero_witness is None


def test_grid_miss_does_not_establish_positive_separation():
    design = [((0, 1), (0, 0.5))]
    reward = Policy("reward_rl", 2, 0, 0)
    sampled = Policy("ai", 1, 1, 0)
    assert minimax_separation(design, [sampled], [reward]).exact_zero_witness is None
    # An off-grid nuisance setting closes the apparent gap.
    match = Policy("ai", 1, 2, 0)
    assert minimax_separation(design, [sampled, match], [reward]).exact_zero_witness == (match, reward)


def test_generator_reverses_feature_relation_at_transfer():
    for context in ("train", "transfer"):
        rows = generate(random.Random(4), "ai", 50, context=context)
        allowed = {(s * v, s * ((v + 1) / 2 if context == "train" else (1 - v) * 0.75))
                   for s in (-1, 1) for v in (-1, -0.5, 0, 0.5, 1)}
        for row in rows:
            assert (row.value[1], row.information[1]) in allowed


def test_training_rejects_transfer_and_lapse_is_shared():
    train = generate(random.Random(1), "ai", 8, context="train")
    test = generate(random.Random(2), "ai", 8, context="transfer")
    with pytest.raises(ValueError):
        fit(train + test, "ai")
    assert math.isfinite(log_likelihood(test, "ai", 2, 1, 0.1))
    with pytest.raises(ValueError):
        log_likelihood(test, "ai", 2, 1, 1)


def test_seeded_recovery_and_firewall():
    a = run_benchmark(seed=11, repetitions=2, train_n=12, test_n=10)
    assert a == run_benchmark(seed=11, repetitions=2, train_n=12, test_n=10)
    assert a["scientific_pass"] is False
    assert a["asankhata_firewall_intact"] is True
    diagnostics = a["design_minimax_diagnostics"]
    assert diagnostics["ai_vs_information_rl"]["exact_zero_witness"] is not None
    assert diagnostics["positive_weight_ai_vs_reward_rl"]["exact_zero_witness"] is None
    assert diagnostics["positive_weight_ai_vs_reward_rl"]["grid_distance_estimate"] > 0
    for row in a["confusion"].values():
        assert sum(row.values()) == 2
    assert a["confusion"]["ai"]["ABSTAIN"] == 2
    assert a["confusion"]["information_rl"]["ai"] == 0
    assert a["confusion"]["information_rl"]["information_rl"] == 0


@pytest.mark.parametrize("scores", [[], [float("nan")], [float("inf")]])
def test_softmax_rejects_invalid(scores):
    with pytest.raises(ValueError):
        softmax(scores)
