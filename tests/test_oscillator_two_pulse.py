from dataclasses import replace
import json
import math

import numpy as np
import pytest

from tools.oscillator_adaptation_rival import ExperimentConfig
from tools.oscillator_adaptation_rival.two_pulse import (
    TwoPulseConfig, _edge_lift, _edges, run_two_pulse,
)
from tools.oscillator_adaptation_rival.experiment import _ring


def small(**kwargs):
    return TwoPulseConfig(dynamics=ExperimentConfig(train_steps=12, test_steps=10,
                          pulse_rad=0.8), gap=3, **kwargs)


def test_paired_reproducible_and_linear_superposition():
    cfg = small()
    result = run_two_pulse(cfg)
    assert result == run_two_pulse(cfg)
    json.dumps(result, allow_nan=False)
    assert result["synthetic_only"] and not result["scientific_pass"]
    for key in ("ab_interaction_rms", "ba_interaction_rms", "order_interaction_rms"):
        assert max(result["traces"]["linear"][key]) < 1e-13
        for mode in result["traces"]:
            assert max(result["traces"][mode][key][:cfg.gap]) < 1e-13
    # Raw order differences need not vanish for a linear system: timing differs.
    assert max(result["traces"]["linear"]["raw_order_rms"]) > 1e-4


def test_fixed_nonlinear_dynamics_can_show_order_interaction():
    result = run_two_pulse(small())
    fixed = result["traces"]["frozen"]
    assert max(fixed["ab_interaction_rms"]) > 1e-5
    assert max(fixed["order_interaction_rms"]) > 1e-5


def test_simultaneous_pulses_commute_but_interaction_need_not_vanish():
    result = run_two_pulse(replace(small(), gap=0))
    for mode, trace in result["traces"].items():
        assert max(trace["raw_order_rms"]) < 1e-13
        assert max(trace["order_interaction_rms"]) < 1e-13
    assert max(result["traces"]["frozen"]["ab_interaction_rms"]) > 1e-5


def test_zero_learning_and_zero_pulse_controls():
    cfg = small()
    no_learning = run_two_pulse(replace(cfg, dynamics=replace(cfg.dynamics, learning_rate=0)))
    assert no_learning["traces"]["adaptive"] == no_learning["traces"]["yoked"]
    assert no_learning["traces"]["adaptive"] == no_learning["traces"]["frozen"]
    for zero in (replace(cfg, amplitude_b=0),
                 replace(cfg, dynamics=replace(cfg.dynamics, pulse_rad=0))):
        for trace in run_two_pulse(zero)["traces"].values():
            for key in ("ab_interaction_rms", "ba_interaction_rms", "order_interaction_rms"):
                assert max(trace[key]) < 1e-13


def test_yoke_uses_unshocked_pre_step_weights_and_all_share_forcing(monkeypatch):
    import tools.oscillator_adaptation_rival.two_pulse as experiment

    calls = []
    advance = experiment._advance

    def observe(theta, j, mask, omega, drive, noise, cfg, **kw):
        result = advance(theta, j, mask, omega, drive, noise, cfg, **kw)
        calls.append((j.copy(), drive.copy(), noise.copy(), result[1].copy()))
        return result

    monkeypatch.setattr(experiment, "_advance", observe)
    cfg = small()
    run_two_pulse(cfg)
    # Seven schedules per mode, with adaptive 00 last in the first block.
    previous_reference = None
    assert len(calls) == cfg.dynamics.test_steps * 4 * 7
    for t in range(cfg.dynamics.test_steps):
        block = calls[t*28:(t+1)*28]
        reference = block[6]
        if previous_reference is not None:
            np.testing.assert_array_equal(reference[0], previous_reference)
        for call in block[7:14]:  # yoked schedules
            np.testing.assert_array_equal(call[0], reference[0])
        for call in block:
            np.testing.assert_array_equal(call[1], reference[1])
            np.testing.assert_array_equal(call[2], reference[2])
        previous_reference = reference[3]


def test_edge_lift_is_rotation_invariant():
    theta = np.array([0., 0.4, -0.3, 1.2])
    edges = _edges(_ring(4))
    np.testing.assert_allclose(_edge_lift(theta + 2.7, edges), _edge_lift(theta, edges),
                               atol=1e-15, rtol=0)


@pytest.mark.parametrize("kwargs", [
    {"gap": -1}, {"gap": 10}, {"gap": True}, {"amplitude_b": math.nan},
    {"amplitude_b": math.inf}, {"amplitude_b": 4},
    {"dynamics": ExperimentConfig(nodes=13)},
    {"dynamics": ExperimentConfig(train_steps=257)},
    {"dynamics": ExperimentConfig(test_steps=129)},
])
def test_rejects_invalid_or_oversized_config(kwargs):
    with pytest.raises(ValueError):
        replace(small(), **kwargs)
