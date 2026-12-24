from dataclasses import replace
import json
import math

import numpy as np
import pytest

from tools.oscillator_adaptation_rival import ExperimentConfig, run_experiment
from tools.oscillator_adaptation_rival.experiment import _edge_error, _energy_proxy, _ring, _step


def small(**kwargs):
    return ExperimentConfig(train_steps=12, test_steps=16, **kwargs)


def test_reproducible_paired_and_frozen_control():
    cfg = small()
    result = run_experiment(cfg)
    assert result == run_experiment(cfg)
    json.dumps(result, allow_nan=False)
    assert result["synthetic_only"] and not result["scientific_pass"]
    frozen = result["conditions"]["frozen"]
    assert frozen["final_control_coupling_sha256"] == result["training_coupling_sha256"]
    assert frozen["final_shock_coupling_sha256"] == result["training_coupling_sha256"]
    assert len(frozen["edge_phase_rmse_rad"]) == cfg.test_steps + 1
    assert frozen["edge_phase_rmse_rad"][0] == result["conditions"]["adaptive"]["edge_phase_rmse_rad"][0]
    assert result["adaptive_minus_frozen_mean_rmse_rad"] == pytest.approx(
        result["conditions"]["adaptive"]["mean_poststep_rmse_rad"] - frozen["mean_poststep_rmse_rad"])


def test_zero_learning_makes_arms_identical():
    result = run_experiment(small(learning_rate=0))
    assert result["conditions"]["frozen"] == result["conditions"]["adaptive"]
    assert result["conditions"]["yoked"] == result["conditions"]["adaptive"]
    assert result["adaptive_minus_frozen_mean_rmse_rad"] == 0
    assert result["adaptive_minus_yoked_mean_rmse_rad"] == 0
    assert result["yoked_minus_frozen_mean_rmse_rad"] == 0


def test_zero_pulse_has_no_response_and_does_not_change_training():
    cfg = small()
    normal = run_experiment(cfg)
    zero = run_experiment(replace(cfg, pulse_rad=0))
    assert normal["training_phase_sha256"] == zero["training_phase_sha256"]
    assert normal["training_coupling_sha256"] == zero["training_coupling_sha256"]
    assert normal["paired_test_forcing_sha256"] == zero["paired_test_forcing_sha256"]
    assert zero["adaptive_minus_yoked_mean_rmse_rad"] == 0
    for arm in zero["conditions"].values():
        assert arm["edge_phase_rmse_rad"] == [0.] * (cfg.test_steps + 1)
        assert arm["control_energy_proxy"] == arm["shock_energy_proxy"]


def test_yoke_replays_unshocked_pre_step_couplings_and_exact_paired_forcing(monkeypatch):
    import tools.oscillator_adaptation_rival.experiment as experiment

    cfg = small()
    calls = []
    step = experiment._step

    def observe(theta, coupling, mask, omega, drive, noise, cfg, *, adaptive):
        out = step(theta, coupling, mask, omega, drive, noise, cfg, adaptive=adaptive)
        calls.append((theta.copy(), coupling.copy(), drive.copy(), noise.copy(),
                      adaptive, out[1].copy()))
        return out

    monkeypatch.setattr(experiment, "_step", observe)
    result = experiment.run_experiment(cfg)
    test_calls = calls[cfg.train_steps:]
    frozen = test_calls[:2 * cfg.test_steps]
    replay = test_calls[2 * cfg.test_steps:]
    assert len(replay) == 4 * cfg.test_steps
    changed_from_frozen = changed_by_shock = False
    for t in range(cfg.test_steps):
        # Order: yoked control, yoked shock, adaptive control, adaptive shock.
        yc, ys, ac, ash = replay[4*t:4*t+4]
        fc, fs = frozen[2*t:2*t+2]
        assert [x[4] for x in (yc, ys, ac, ash)] == [False, False, True, True]
        np.testing.assert_array_equal(yc[0], ac[0])
        for call in (yc, ys):
            np.testing.assert_array_equal(call[1], ac[1])
        for call in (yc, ys, ac, ash, fc, fs):
            np.testing.assert_array_equal(call[2], ac[2])
            np.testing.assert_array_equal(call[3], ac[3])
        if t:
            np.testing.assert_array_equal(ac[1], replay[4*(t-1)+2][5])
        changed_from_frozen |= not np.array_equal(ac[1], fc[1])
        changed_by_shock |= not np.array_equal(ac[5], ash[5])
    assert changed_from_frozen and changed_by_shock
    arms = result["conditions"]
    assert arms["yoked"]["control_energy_proxy"] == arms["adaptive"]["control_energy_proxy"]
    assert result["adaptive_minus_yoked_mean_rmse_rad"] == pytest.approx(
        arms["adaptive"]["mean_poststep_rmse_rad"] - arms["yoked"]["mean_poststep_rmse_rad"])
    assert arms["adaptive"]["edge_phase_rmse_rad"] != arms["yoked"]["edge_phase_rmse_rad"]


@pytest.mark.parametrize("pulse", [1e16, -1e16, math.tau, -math.tau,
                                  math.nextafter(math.pi, math.inf),
                                  math.nextafter(-math.pi, -math.inf)])
def test_rejects_pulses_outside_principal_interval(pulse):
    with pytest.raises(ValueError, match="pulse_rad.*pi"):
        small(pulse_rad=pulse)


@pytest.mark.parametrize("pulse", [-math.pi, -1.2, 0., 1.2, math.pi])
def test_pulse_matches_independent_initial_edge_response(pulse):
    cfg = small(pulse_rad=pulse)
    result = run_experiment(cfg)
    # Only the two ring edges incident to node zero change. The chord's
    # principal angle gives the edge error without using the implementation's
    # modulo or edge metric as the oracle.
    angle = abs(math.atan2(math.sin(pulse), math.cos(pulse)))
    expected = math.sqrt(2 / cfg.nodes) * angle
    for arm in ("frozen", "adaptive"):
        assert result["conditions"][arm]["edge_phase_rmse_rad"][0] == pytest.approx(expected, abs=2e-15)


@pytest.mark.parametrize("drift,noise,match", [
    (4.0, 0.0, "phase increment"),
    (0.0, -4.0, "phase increment"),
    (2.0, 2.0, "combined phase increment"),
])
def test_step_rejects_unresolved_phase_increments(drift, noise, match):
    cfg = small(dt=0.1)
    mask = _ring(4)
    zero = np.zeros(4)
    with pytest.raises(ValueError, match=match):
        _step(zero, np.zeros((4, 4)), mask, np.full(4, drift / cfg.dt),
              zero, np.full(4, noise), cfg, adaptive=False)


def test_phase_increment_boundary_is_supported():
    cfg = small(dt=0.1)
    mask = _ring(4)
    zero = np.zeros(4)
    theta, _ = _step(zero, np.zeros((4, 4)), mask, np.full(4, 10.0),
                     zero, np.full(4, math.pi - 1.0), cfg, adaptive=False)
    np.testing.assert_allclose(theta, math.pi)


@pytest.mark.parametrize("kwargs", [{"frequency_sd": 1000.0}, {"noise_sd": 1000.0}])
def test_experiment_rejects_unresolved_forcing(kwargs):
    with pytest.raises(ValueError, match="phase increment"):
        run_experiment(small(**kwargs))


def test_simultaneous_update_symmetric_bounded_and_frozen():
    cfg = small(learning_rate=5, max_coupling=0.6)
    mask = _ring(4)
    theta = np.array([0., np.pi, 0., 0.])
    j = mask.astype(float) * cfg.initial_coupling
    zero = np.zeros(4)
    next_theta, updated = _step(theta, j, mask, zero, zero, zero, cfg, adaptive=True)
    frozen_theta, frozen = _step(theta, j, mask, zero, zero, zero, cfg, adaptive=False)
    np.testing.assert_array_equal(next_theta, frozen_theta)
    np.testing.assert_array_equal(frozen, j)
    np.testing.assert_array_equal(updated, updated.T)
    assert np.all(updated[~mask] == 0) and np.all((updated >= 0) & (updated <= cfg.max_coupling))
    assert updated[0, 1] == pytest.approx(0.125)
    assert updated[2, 3] == pytest.approx(0.6)
    np.testing.assert_array_equal(j, mask * cfg.initial_coupling)


def test_edge_metric_is_rotation_invariant_and_energy_counts_each_edge_once():
    mask = _ring(4)
    theta = np.array([0., 0.2, 0.4, 0.6])
    assert _edge_error(theta + 1.1, theta, mask) == pytest.approx(0, abs=1e-15)
    j = mask.astype(float)
    assert _energy_proxy(np.zeros(4), j, mask) == -4


def test_rejects_unstable_euler_phase_coupling():
    # Previously the alternating ring mode grew by ~39 per step rather than
    # decaying: 1 - 2*J*dt = -39 for J=100, dt=.2.
    with pytest.raises(ValueError, match="Euler stiffness"):
        ExperimentConfig(dt=0.2, learning_rate=0, initial_coupling=100, max_coupling=100)
    # The conservative boundary itself is accepted.
    ExperimentConfig(dt=0.2, initial_coupling=1.25, max_coupling=1.25)


def test_phase_step_resolves_small_alternating_mode():
    cfg = ExperimentConfig(dt=0.1, learning_rate=0, initial_coupling=1, max_coupling=1)
    mask = _ring(4)
    theta = np.array([1e-6, -1e-6, 1e-6, -1e-6])
    zero = np.zeros(4)
    stepped, _ = _step(theta, mask.astype(float), mask, zero, zero, zero, cfg, adaptive=False)
    amplitude = np.angle(np.exp(1j * stepped))[0] / theta[0]
    assert amplitude == pytest.approx(1 - 2 * cfg.dt, abs=1e-10)


def test_finite_extremes_fail_closed_instead_of_returning_nan():
    # The original overflow reproduction is outside the stiffness domain.
    with pytest.raises(ValueError, match="Euler stiffness"):
        ExperimentConfig(seed=0, nodes=64, train_steps=1, test_steps=1,
                         learning_rate=0, initial_coupling=1e308, max_coupling=1e308)
    # Even within the coupling domain, finite forcing scales can overflow.
    cfg = ExperimentConfig(seed=0, nodes=64, train_steps=1, test_steps=1,
                           frequency_sd=1e308, drive_amplitude=1e308)
    with pytest.raises(ValueError, match="overflow|nonfinite"):
        run_experiment(cfg)


def test_rejects_unrepresentable_integer_parameter():
    with pytest.raises(ValueError, match="finite numeric"):
        ExperimentConfig(frequency_sd=10**400)


@pytest.mark.parametrize("kwargs", [
    {"nodes": 2}, {"nodes": True}, {"seed": -1}, {"train_steps": 0},
    {"test_steps": 10001}, {"dt": float("nan")}, {"dt": 0},
    {"learning_rate": -1}, {"learning_rate": 100}, {"initial_coupling": 2},
    {"noise_sd": -1}, {"drive_amplitude": float("inf")},
])
def test_rejects_invalid_config(kwargs):
    with pytest.raises(ValueError):
        replace(ExperimentConfig(), **kwargs)
