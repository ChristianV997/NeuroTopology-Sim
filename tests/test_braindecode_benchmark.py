import os

import numpy as np
import pytest

from tools.neurotech_benchmark.braindecode import SignalLayout, evaluate_eegnet

LAYOUT = SignalLayout(("C1", "C2", "C3", "C4"), "average", "V")
SMALL_LAYOUT = SignalLayout(("C1", "C2", "C3"), "average", "V")


def evaluate_small(*args):
    return evaluate_eegnet(*args, sfreq=128, train_layout=SMALL_LAYOUT, test_layout=SMALL_LAYOUT)


def test_rejects_participant_leakage_before_optional_import():
    x = np.zeros((2, 3, 128))
    with pytest.raises(ValueError, match="overlap"):
        evaluate_small(x, [0, 1], ["a", "b"], x, [0, 1], ["c", "a"])


def test_rejects_unknown_labels_and_invalid_shapes():
    x = np.zeros((2, 3, 128))
    with pytest.raises(ValueError, match="classes"):
        evaluate_small(x, [0, 1], ["a", "b"], x, [0, 2], ["c", "d"])
    with pytest.raises(ValueError, match="3D"):
        evaluate_small(x[0], [0, 1], ["a", "b"], x, [0, 1], ["c", "d"])


@pytest.mark.parametrize("value", [1j, 1e100, float('nan')])
def test_rejects_nonreal_or_unrepresentable_values(value):
    x = np.full((2, 3, 128), value)
    with pytest.raises(ValueError, match="finite real|representable"):
        evaluate_small(x, [0, 1], ["a", "b"], x, [0, 1], ["c", "d"])


def test_rejects_layout_mismatch():
    x = np.zeros((2, 4, 256))
    other = SignalLayout(LAYOUT.channel_ids[::-1], "average", "V")
    with pytest.raises(ValueError, match="channel order"):
        evaluate_eegnet(x, [0, 1], ["a", "a"], x, [0, 1], ["b", "b"],
                        sfreq=128, train_layout=LAYOUT, test_layout=other)


def test_real_eegnet_participant_disjoint_smoke():
    if os.environ.get("NTS_REQUIRE_NEURAL_BACKEND") != "1":
        pytest.importorskip("braindecode")
    rng = np.random.default_rng(7)
    train = rng.normal(size=(8, 4, 256))
    test = rng.normal(size=(4, 4, 256))
    result = evaluate_eegnet(train, np.arange(8) % 2, ["train"] * 8,
                             test, np.arange(4) % 2, ["held-out"] * 4,
                             sfreq=128, epochs=1, train_layout=LAYOUT, test_layout=LAYOUT)
    assert 0 <= result.accuracy <= 1
    assert result.train_participants == ("train",)
    assert result.test_participants == ("held-out",)
    assert result.participant_mean_accuracy == result.accuracy
    assert result.scientific_pass is False
