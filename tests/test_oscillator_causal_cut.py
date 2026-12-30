from dataclasses import replace
import json
import math

import numpy as np
import pytest

from tools.oscillator_adaptation_rival import ExperimentConfig
from tools.oscillator_adaptation_rival.causal_cut import (
    CausalCutConfig, _chord, run_causal_cut,
)


def small(**kwargs):
    return CausalCutConfig(dynamics=ExperimentConfig(
        seed=2, nodes=12, train_steps=12, test_steps=8, pulse_rad=0.8), **kwargs)


def traces(result):
    return {topology: {mode: np.asarray(values) for mode, values in
                       conditions["node_chord_response"].items()}
            for topology, conditions in result["conditions"].items()}


def test_cut_excludes_remote_response_and_respects_discrete_cone():
    cfg = small()
    result = run_causal_cut(cfg)
    assert result == run_causal_cut(cfg)
    json.dumps(result, allow_nan=False)
    assert result["synthetic_only"] and not result["scientific_pass"]
    assert result["cut_edges"] == [[1, 2], [11, 10]]
    outside = result["outside_nodes"]
    assert outside == list(range(2, 11))
    values = traces(result)
    for mode in ("adaptive", "yoked", "frozen"):
        np.testing.assert_array_equal(values["cut"][mode][:, outside], 0)
        intact = values["intact"][mode]
        # Row 0 is immediately after the kick; one simultaneous update cannot
        # transmit the kick across two edges.
        assert intact[0, 2] == intact[1, 2] == 0
        assert intact[2, 2] > 1e-8


def test_sham_zero_coupling_and_zero_learning():
    cfg = small()
    sham = replace(cfg, dynamics=replace(cfg.dynamics, pulse_rad=0))
    uncoupled = replace(cfg, dynamics=replace(cfg.dynamics, initial_coupling=0, learning_rate=0))
    fixed = replace(cfg, dynamics=replace(cfg.dynamics, learning_rate=0))
    for modes in traces(run_causal_cut(sham)).values():
        for response in modes.values():
            np.testing.assert_array_equal(response, 0)
    for modes in traces(run_causal_cut(uncoupled)).values():
        for response in modes.values():
            np.testing.assert_array_equal(response[:, 1:], 0)
    for modes in traces(run_causal_cut(fixed)).values():
        np.testing.assert_array_equal(modes["adaptive"], modes["yoked"])
        np.testing.assert_array_equal(modes["adaptive"], modes["frozen"])


def test_mask_normalization_seams_and_yoke_use_pre_step_state(monkeypatch):
    import tools.oscillator_adaptation_rival.causal_cut as experiment

    cfg = small()
    calls = []
    step = experiment._step

    def observe(theta, j, mask, omega, drive, noise, dynamics, *, adaptive):
        output = step(theta, j, mask, omega, drive, noise, dynamics, adaptive=adaptive)
        calls.append((j.copy(), mask.copy(), drive.copy(), noise.copy(), output[1].copy()))
        return output

    monkeypatch.setattr(experiment, "_step", observe)
    run_causal_cut(cfg)
    calls = calls[cfg.dynamics.train_steps:]
    n = cfg.dynamics.test_steps
    assert len(calls) == 2 * n * 6
    for topology in range(2):
        previous = None
        for t in range(n):
            block = calls[(topology * n + t) * 6:(topology * n + t + 1) * 6]
            reference = block[0][0]
            if previous is not None:
                expected = previous.copy()
                if topology:
                    expected[1, 2] = expected[2, 1] = 0
                    expected[11, 10] = expected[10, 11] = 0
                np.testing.assert_array_equal(reference, expected)
            previous = block[0][4]
            for call in block:
                np.testing.assert_array_equal(call[1].sum(axis=1), 2)
                np.testing.assert_array_equal(call[2], block[0][2])
                np.testing.assert_array_equal(call[3], block[0][3])
                if topology:
                    assert call[0][1, 2] == call[0][2, 1] == 0
                    assert call[0][11, 10] == call[0][10, 11] == 0
            np.testing.assert_array_equal(block[1][0], reference)
            np.testing.assert_array_equal(block[4][0], reference)


def test_chord_is_wrap_invariant_and_radius_zero_isolates_source():
    a = np.array([0.1, 2.0])
    b = np.array([6.2, 1.0])
    np.testing.assert_allclose(_chord(a + 2 * math.pi, b), _chord(a, b), atol=1e-15)
    result = run_causal_cut(small(radius=0))
    for response in traces(result)["cut"].values():
        np.testing.assert_array_equal(response[:, 1:], 0)


@pytest.mark.parametrize("radius", [-1, True, 6, 100, 1.5])
def test_invalid_radius(radius):
    with pytest.raises(ValueError, match="radius"):
        small(radius=radius)


@pytest.mark.parametrize("dynamics", [ExperimentConfig(nodes=13),
    ExperimentConfig(train_steps=257), ExperimentConfig(test_steps=129)])
def test_budget_rejected(dynamics):
    with pytest.raises(ValueError, match="budget"):
        CausalCutConfig(dynamics=dynamics)


def test_unresolved_forcing_is_rejected():
    cfg = small()
    with pytest.raises(ValueError, match="increment"):
        run_causal_cut(replace(cfg, dynamics=replace(cfg.dynamics, drive_amplitude=1e100)))
