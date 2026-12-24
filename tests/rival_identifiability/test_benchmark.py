import math
import random

import pytest

from tools.rival_identifiability.models import equivalent_logits, probabilities, softmax
from tools.rival_identifiability.benchmark import (
    Trial, decide, fit, generate, log_likelihood, run_benchmark,
)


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
    for row in a["confusion"].values():
        assert sum(row.values()) == 2
    assert a["confusion"]["ai"]["ABSTAIN"] == 2
    assert a["confusion"]["information_rl"]["ai"] == 0
    assert a["confusion"]["information_rl"]["information_rl"] == 0


@pytest.mark.parametrize("scores", [[], [float("nan")], [float("inf")]])
def test_softmax_rejects_invalid(scores):
    with pytest.raises(ValueError):
        softmax(scores)
