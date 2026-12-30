import numpy as np
import pytest

from tools.neurotech_benchmark.participant_metrics import (
    balanced_participant_score, participant_summary,
)


def test_balanced_score_equal_class_weight_and_missing_class():
    truth = [0, 0, 0, 1]
    assert balanced_participant_score(truth, [0, 0, 0, 0], [0, 1]) == 0.5
    assert balanced_participant_score([0, 0], [0, 0], [0, 1]) is None
    with pytest.raises(ValueError, match="unknown class"):
        balanced_participant_score(truth, [0, 0, 0, 2], [0, 1])


def test_paired_bootstrap_uses_participants_and_joint_missingness():
    scores = {"spectral": {"a": 0.2, "b": 0.8, "c": None},
              "rival": {"a": 0.4, "b": 1.0, "c": 0.9}}
    result = participant_summary(scores, draws=1000, seed=17)
    assert result == participant_summary(scores, draws=1000, seed=17)
    rival = result["models"]["rival"]
    assert rival["score"]["n"] == 3
    assert rival["paired_delta"]["n"] == 2
    assert rival["paired_delta"]["mean"] == pytest.approx(0.2)
    np.testing.assert_allclose(rival["paired_delta"]["ci95"], [0.2, 0.2])


def test_missing_and_single_participant_do_not_get_intervals():
    result = participant_summary({"spectral": {"a": None, "b": 0.5},
                                  "rival": {"a": 0.7, "b": None}}, draws=100)
    assert result["models"]["rival"]["paired_delta"] == {"n": 0, "mean": None, "ci95": None}
    assert result["models"]["spectral"]["score"]["ci95"] is None
    with pytest.raises(ValueError, match="participant keys"):
        participant_summary({"spectral": {"a": 0.5}, "rival": {"b": 0.5}})
    with pytest.raises(ValueError, match="finite proportions"):
        participant_summary({"spectral": {"a": float("nan")}})
