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
    for values in no_learning["adaptive_yoked_vector_difference_rms"].values():
        assert max(values) == 0
    assert all(value == 0 for value in
               no_learning["post_second_adaptive_yoked_vector_difference_rms"].values())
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


def test_vector_difference_rms_matches_independent_edge_recomputation(monkeypatch):
    import tools.oscillator_adaptation_rival.two_pulse as experiment

    phases = []
    advance = experiment._advance

    def observe(*args, **kwargs):
        result = advance(*args, **kwargs)
        phases.append(result[0].copy())
        return result

    monkeypatch.setattr(experiment, "_advance", observe)
    cfg = small()
    result = run_two_pulse(cfg)
    n = cfg.dynamics.nodes
    edges = sorted({tuple(sorted((i, (i + 1) % n))) for i in range(n)})
    squared = {key: [] for key in ("ab", "ba", "order")}
    schedules = ("AB", "BA", "A0", "0B", "B0", "0A", "00")
    for t in range(cfg.dynamics.test_steps):
        def edge_interactions(mode, a, b):
            start = t * 28 + mode * 7
            v = {s: float(phases[start + k][b] - phases[start + k][a])
                 for k, s in enumerate(schedules)}
            ab = math.fsum((v["AB"], -v["A0"], -v["0B"], v["00"]))
            ba = math.fsum((v["BA"], -v["B0"], -v["0A"], v["00"]))
            return {"ab": ab, "ba": ba, "order": ab - ba}

        step_squared = {key: [] for key in squared}
        for a, b in edges:
            adaptive, yoked = edge_interactions(0, a, b), edge_interactions(1, a, b)
            for key in squared:
                step_squared[key].append((adaptive[key] - yoked[key]) ** 2)
        for key, values in step_squared.items():
            expected = math.sqrt(math.fsum(values) / len(edges))
            assert result["adaptive_yoked_vector_difference_rms"][key][t] == pytest.approx(
                expected, abs=2e-15)
            if t >= cfg.gap:
                squared[key].extend(values)
    for key, values in squared.items():
        expected = math.sqrt(math.fsum(values) / len(values))
        assert result["post_second_adaptive_yoked_vector_difference_rms"][key] == pytest.approx(
            expected, abs=2e-15)
    # RMS of a vector difference is not the difference of the two RMS values.
    a = result["traces"]["adaptive"]["ab_interaction_rms"]
    y = result["traces"]["yoked"]["ab_interaction_rms"]
    d = result["adaptive_yoked_vector_difference_rms"]["ab"]
    assert max(abs(d[t] - abs(a[t] - y[t])) for t in range(cfg.gap, len(d))) > 1e-6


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
