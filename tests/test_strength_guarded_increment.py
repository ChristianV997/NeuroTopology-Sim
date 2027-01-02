"""Made-up data only: the stricter option beside topology_increment."""
import numpy as np
import pytest

pytest.importorskip("sklearn")
pytest.importorskip("ripser")

from tools.neurotech_benchmark import strength_guarded_increment as guarded  # noqa: E402
from tools.neurotech_benchmark.topology_increment import (ABSTAIN, evaluate,  # noqa: E402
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


def test_planted_topology_is_still_found():
    result = guarded.run(planted_data("topology", seed=0))
    assert result["verdict"] == ABSTAIN  # overlapping LOSO folds: diagnostic only
    assert result["diagnostic_gain_criterion_met"] is True


@pytest.mark.parametrize("scenario", ["eeg_only", "body_confound", "null"])
def test_planted_non_topology_is_not_credited(scenario):
    assert guarded.run(planted_data(scenario, seed=0), seed=0)["diagnostic_gain_criterion_met"] is False


def test_stronger_rhythm_fools_the_single_baseline_but_not_this_one():
    single, strict = [], []
    for seed in range(5):
        data = stronger_rhythm(seed)
        single.append(evaluate(ordinary_features(data["epochs"], FS), data["body"],
                               topology_features(data["epochs"]), data["labels"],
                               data["participants"], seed=seed)["gain"])
        strict.append(guarded.run(data, seed=seed)["diagnostic_gain_criterion_met"])
    assert max(single) > 0  # single baseline is fooled into a positive gain
    assert strict == [False] * 5


def test_compact_features_do_not_depend_on_channel_order():
    epochs = stronger_rhythm(1, participants=1, epochs=4)["epochs"]
    order = np.random.default_rng(0).permutation(epochs.shape[1])
    np.testing.assert_allclose(guarded.compact_features(epochs, FS),
                               guarded.compact_features(epochs[:, order], FS))


def test_negative_minimum_gain_is_refused():
    with pytest.raises(ValueError):
        guarded.guarded_evaluate(None, None, None, None, None, None, min_gain=-1.0)
