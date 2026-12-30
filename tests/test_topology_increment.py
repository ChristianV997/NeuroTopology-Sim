"""Made-up data only. Each scenario plants a known signal structure, not an inferential verdict."""
import importlib.util
import json
import os

import numpy as np
import pytest

from tools.neurotech_benchmark import topology_increment as harness


def _need(*modules):
    missing = [name for name in modules if importlib.util.find_spec(name) is None]
    if missing:
        if os.environ.get("NTS_STRICT_OPTIONAL_DEPS") == "1":
            pytest.fail(f"backends required: {missing}")
        pytest.skip(f"needs {missing}")


def test_sign_flip_counts_every_pattern():
    assert harness.sign_flip_p([0.3, 0.2, 0.1]) == pytest.approx(1 / 8)
    assert harness.sign_flip_p([-0.3, -0.2, -0.1]) == pytest.approx(1.0)
    assert harness.sign_flip_p([0.0, 0.0]) == pytest.approx(1.0)
    assert harness.sign_flip_p(np.full(30, 0.1)) < 0.001


def test_planted_recordings_match_in_power_and_differ_only_where_stated():
    data = harness.planted_data("topology", participants=6, epochs=20, seed=1)
    power = data["epochs"].var(axis=-1).mean(axis=1)
    assert power[data["labels"] == 0].mean() == pytest.approx(power[data["labels"] == 1].mean(), rel=0.03)
    louder = harness.planted_data("eeg_only", participants=6, epochs=20, seed=1)
    power = louder["epochs"].var(axis=-1).mean(axis=1)
    assert power[louder["labels"] == 1].mean() > 1.2 * power[louder["labels"] == 0].mean()


def test_topology_features_ignore_channel_order():
    _need("ripser")
    X = harness.planted_data("topology", participants=6, epochs=4)["epochs"][:4]
    order = np.random.default_rng(0).permutation(X.shape[1])
    np.testing.assert_allclose(harness.topology_features(X), harness.topology_features(X[:, order]), atol=1e-5)


def test_shared_source_positive_control_is_visible_in_ordinary_correlations():
    # Centered orthogonal rows make the shared-source correlation exact.
    from itertools import product
    bits = np.asarray(list(product((-1.0, 1.0), repeat=4)))
    basis = np.stack([bits[:, i] for i in range(4)])
    rho = 0.4
    mixed = np.sqrt(rho) * basis[0] + np.sqrt(1 - rho) * basis[1:]
    np.testing.assert_allclose(np.corrcoef(mixed)[np.triu_indices(3, 1)], rho)
    # A common source alone creates correlations without pairwise coupling.
    np.testing.assert_allclose(np.corrcoef(basis[1:]), np.eye(3), atol=1e-12)


def test_shared_source_does_not_create_a_persistent_h1_loop():
    _need("ripser")
    from itertools import product
    bits = np.asarray(list(product((-1.0, 1.0), repeat=4)))
    basis = bits.T
    mixed = np.sqrt(0.4) * basis[0] + np.sqrt(0.6) * basis[1:]
    features = harness.topology_features(mixed[None, ...])
    assert features[0, 4] == pytest.approx(0, abs=1e-6)  # No positive-length H1 bar.


@pytest.mark.parametrize("scenario", harness.SCENARIOS)
def test_harness_abstains_despite_planted_structure(scenario):
    _need("ripser", "sklearn")
    synthetic = harness.planted_data(scenario, seed=3)
    report = harness.run(synthetic)
    assert report["verdict"] == harness.ABSTAIN, report
    assert report["p_value"] is None and report["shuffled_topology_p_value"] is None
    assert report["scientific_pass"] is False and report["participants"] == 12
    json.dumps(report, allow_nan=False)


def test_calibration_remains_descriptive():
    _need("ripser", "sklearn")
    report = harness.calibrate(20)
    print(json.dumps(report["scenarios"], sort_keys=True))
    for name, scenario in report["scenarios"].items():
        assert scenario["reported_adds"] == 0
        assert scenario["planted_answer"] == (harness.ADDS if name == "topology" else harness.NO_GAIN)
        assert scenario["expected_inferential_verdict"] == harness.ABSTAIN
        assert scenario["reported_abstentions"] == scenario["seeds"]
    assert report["scientific_pass"] is False


def test_planted_answer_is_distinct_from_inferential_abstention(monkeypatch):
    # Exercise reporting even when optional topology backends are unavailable.
    monkeypatch.setattr(harness, "planted_data", lambda scenario, **kwargs: scenario)
    monkeypatch.setattr(harness, "run", lambda data, **kwargs: {
        "gain": 0.5 if data == "topology" else 0.0,
        "verdict": harness.ABSTAIN,
    })
    report = harness.calibrate(2)
    for name, result in report["scenarios"].items():
        assert result["planted_answer"] == (harness.ADDS if name == "topology" else harness.NO_GAIN)
        assert result["expected_inferential_verdict"] == harness.ABSTAIN
        assert result["reported_abstentions"] == 2
        assert result["reported_adds"] == 0
    assert report["scientific_pass"] is False


def test_bad_input_is_refused():
    block = np.zeros((12, 2))
    labels = np.arange(12) % 2
    with pytest.raises(ValueError, match="participants"):
        harness.evaluate(block, block, block, labels, np.repeat(["a", "b", "c"], 4))
    with pytest.raises(ValueError, match="aligned"):
        harness.evaluate(block[:5], block, block, labels, np.repeat(list("abcdef"), 2))
    with pytest.raises(ValueError, match="0/1"):
        harness.evaluate(block, block, block, np.zeros(12, dtype=int), np.repeat(list("abcdef"), 2))


def test_command_reads_a_local_feature_file(tmp_path):
    _need("ripser", "sklearn")
    data = harness.planted_data("topology", participants=8, epochs=10)
    path = tmp_path / "epochs.npz"
    np.savez(path, **data)
    out = tmp_path / "report.json"
    assert harness.main(["features", "--input", str(path), "--output", str(out)]) == 0
    assert json.loads(out.read_text(encoding="utf-8"))["participants"] == 8
