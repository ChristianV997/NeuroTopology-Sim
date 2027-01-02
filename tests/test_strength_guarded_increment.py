"""Made-up data only: descriptive-only dual-baseline companion beside topology_increment."""
import numpy as np
import pytest

pytest.importorskip("sklearn")
pytest.importorskip("ripser")

from tools.neurotech_benchmark import strength_guarded_increment as guarded  # noqa: E402
from tools.neurotech_benchmark.topology_increment import (ABSTAIN, ADDS, evaluate,  # noqa: E402
                                                          ordinary_features, planted_data,
                                                          topology_features)

FS = 128.0


def stronger_rhythm(seed, *, participants=12, epochs=20):
    """A plane wave in fixed sensor noise; label 1 only makes the wave 15% stronger."""
    rng = np.random.default_rng(seed)
    t = np.arange(int(FS * 4)) / FS
    y, x = (a.ravel() for a in np.mgrid[0:6, 0:6])
    data, labels, people = [], [], []
    for person in range(participants):
        for label in rng.permutation(np.arange(epochs) % 2):
            angle = rng.uniform(0, 2 * np.pi)
            lag = 0.6 * (x * np.cos(angle) + y * np.sin(angle))
            wave = np.sin(2 * np.pi * 10 * t[None, :] - lag[:, None] + rng.uniform(0, 6.3))
            data.append((1.15 if label else 1.0) * wave + rng.normal(0, 4.0, (36, len(t))))
            labels.append(int(label))
            people.append(person)
    return {"epochs": np.asarray(data), "sfreq": FS, "labels": np.asarray(labels),
            "participants": np.asarray(people), "body": rng.normal(size=(len(labels), 2))}


def _assert_abstain_contract(result: dict) -> None:
    assert result["schema_version"] == guarded.SCHEMA_VERSION
    assert result["verdict"] == ABSTAIN
    assert result["verdict"] != ADDS
    assert result["evidence_class"] == "DIAGNOSTIC_FLOAT_ONLY"
    assert result["p_value"] is None
    assert result["scientific_pass"] is False
    assert set(result["descriptive_gains"]) == {"ordinary", "compact"}
    for comparison in result["comparisons"].values():
        assert comparison["verdict"] == ABSTAIN
        assert comparison["evidence_class"] == "DIAGNOSTIC_FLOAT_ONLY"
        assert comparison["p_value"] is None


def test_planted_topology_shows_positive_descriptive_gain_against_both_and_abstains():
    result = guarded.run(planted_data("topology", seed=0), seed=0)
    _assert_abstain_contract(result)
    assert result["positive_against_both"] is True
    assert result["meets_min_gain_against_both"] is True
    assert result["descriptive_gains"]["ordinary"] >= guarded.MIN_GAIN
    assert result["descriptive_gains"]["compact"] >= guarded.MIN_GAIN
    assert result["smallest_gain"] == min(result["descriptive_gains"].values())


@pytest.mark.parametrize("scenario", ["eeg_only", "body_confound", "null"])
def test_planted_non_topology_does_not_meet_dual_baseline_min_gain_and_abstains(scenario):
    result = guarded.run(planted_data(scenario, seed=0), seed=0)
    _assert_abstain_contract(result)
    assert result["meets_min_gain_against_both"] is False


def test_stronger_rhythm_never_emits_adds_and_compact_baseline_reduces_gain():
    ordinary_gains, compact_gains, positive_both = [], [], []
    for seed in range(5):
        data = stronger_rhythm(seed)
        single = evaluate(ordinary_features(data["epochs"], FS), data["body"],
                          topology_features(data["epochs"]), data["labels"],
                          data["participants"], seed=seed)
        assert single["verdict"] == ABSTAIN
        result = guarded.run(data, seed=seed)
        _assert_abstain_contract(result)
        assert result["descriptive_gains"]["ordinary"] == pytest.approx(single["gain"])
        ordinary_gains.append(result["descriptive_gains"]["ordinary"])
        compact_gains.append(result["descriptive_gains"]["compact"])
        positive_both.append(result["positive_against_both"])
    assert float(np.mean(ordinary_gains)) > 0.0
    assert float(np.mean(compact_gains)) < 0.0
    assert sum(positive_both) < sum(g > 0.0 for g in ordinary_gains)


def test_compact_features_do_not_depend_on_channel_order():
    epochs = stronger_rhythm(1, participants=1, epochs=4)["epochs"]
    order = np.random.default_rng(0).permutation(epochs.shape[1])
    np.testing.assert_allclose(guarded.compact_features(epochs, FS),
                               guarded.compact_features(epochs[:, order], FS))


@pytest.mark.parametrize("bad_min_gain", [-1.0, float("nan"), float("inf"), True])
def test_invalid_minimum_gain_is_refused(bad_min_gain):
    with pytest.raises(ValueError):
        guarded.guarded_evaluate(None, None, None, None, None, None, min_gain=bad_min_gain)
