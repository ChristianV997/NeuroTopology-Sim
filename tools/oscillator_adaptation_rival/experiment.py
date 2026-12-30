"""Matched synthetic phase-oscillator perturbation experiment; no real data."""
from __future__ import annotations

from dataclasses import asdict, dataclass
from hashlib import sha256
import math

import numpy as np


@dataclass(frozen=True)
class ExperimentConfig:
    seed: int = 7
    nodes: int = 6
    train_steps: int = 160
    test_steps: int = 100
    dt: float = 0.05
    learning_rate: float = 0.7
    initial_coupling: float = 0.5
    max_coupling: float = 1.5
    frequency_sd: float = 0.15
    noise_sd: float = 0.03
    drive_amplitude: float = 0.15
    pulse_rad: float = 1.2

    def __post_init__(self):
        for key in ("seed", "nodes", "train_steps", "test_steps"):
            if type(getattr(self, key)) is not int:
                raise ValueError(f"{key} must be an integer")
        if self.seed < 0 or not 3 <= self.nodes <= 64 or not all(
                1 <= x <= 10000 for x in (self.train_steps, self.test_steps)):
            raise ValueError("invalid seed or bounded simulation dimensions")
        values = (self.dt, self.learning_rate, self.initial_coupling, self.max_coupling,
                  self.frequency_sd, self.noise_sd, self.drive_amplitude, self.pulse_rad)
        try:
            finite = all(type(x) in (int, float) and math.isfinite(x) for x in values)
        except OverflowError:
            finite = False
        if not finite:
            raise ValueError("finite numeric parameters required")
        # A phase kick has a representative in [-pi, pi]. Requiring that
        # representation avoids inaccurate reduction by float64 2*pi for
        # large inputs (and loss of the existing phase when adding them).
        if abs(self.pulse_rad) > math.pi:
            raise ValueError("pulse_rad must be in [-pi, pi] radians")
        if not (0 < self.dt <= 0.2 and 0 <= self.learning_rate * self.dt <= 1
                and 0 <= self.initial_coupling <= self.max_coupling
                and self.max_coupling > 0 and min(self.frequency_sd, self.noise_sd,
                                                 self.drive_amplitude) >= 0):
            raise ValueError("invalid integration, coupling, or noise parameters")
        # For the degree-normalized phase coupling, the phase Jacobian has
        # infinity norm at most 2*Jmax. Limit dt*||J|| to 0.5 conservatively.
        # This resolves coupling stiffness; it is not a global accuracy proof.
        if self.dt * self.max_coupling > 0.25:
            raise ValueError("Euler stiffness: require dt * max_coupling <= 0.25")


def _require_finite(*arrays):
    if not all(np.isfinite(value).all() for value in arrays):
        raise ValueError("nonfinite oscillator state or forcing")


def _ring(n):
    mask = np.zeros((n, n), dtype=bool)
    i = np.arange(n)
    mask[i, (i + 1) % n] = True
    return mask | mask.T


def _step(theta, coupling, mask, omega, drive, noise, cfg, *, adaptive):
    # All right-hand sides use the old state (simultaneous Euler update).
    delta = theta[None, :] - theta[:, None]
    velocity = omega + drive + (coupling * np.sin(delta)).sum(axis=1) / mask.sum(axis=1)
    drift_increment = cfg.dt * velocity
    _require_finite(drift_increment, noise)
    # Large increments alias on the circle and can erase the old phase in
    # floating-point addition. Reject rather than report an unresolved step.
    if np.any(np.abs(drift_increment) > math.pi) or np.any(np.abs(noise) > math.pi):
        raise ValueError("phase increment exceeds supported pi radians per step")
    increment = drift_increment + noise
    if np.any(np.abs(increment) > math.pi):
        raise ValueError("combined phase increment exceeds supported pi radians per step")
    next_theta = (theta + increment) % (2 * np.pi)
    if adaptive:
        next_coupling = np.where(mask, np.clip(
            coupling + cfg.dt * cfg.learning_rate * (np.cos(delta) - coupling),
            0, cfg.max_coupling), 0.)
    else:
        next_coupling = coupling.copy()
    _require_finite(next_theta, next_coupling)
    return next_theta, next_coupling


def _edge_error(shocked, control, mask):
    a, b = np.where(np.triu(mask, 1))
    delta = (shocked[b] - shocked[a]) - (control[b] - control[a])
    wrapped = np.arctan2(np.sin(delta), np.cos(delta))
    return float(np.sqrt(np.mean(wrapped ** 2)))


def _energy_proxy(theta, coupling, mask):
    a, b = np.where(np.triu(mask, 1))
    return float(-np.sum(coupling[a, b] * np.cos(theta[b] - theta[a])))


def _digest(array):
    return sha256(array.astype("<f8", copy=False).tobytes()).hexdigest()


def run_experiment(config: ExperimentConfig = ExperimentConfig()) -> dict:
    """Train once, then compare frozen, adaptive and yoked paired runs.

    All arms start at the same learned coupling and phase, with identical
    exogenous drive and noise. No test outcomes select parameters.
    """
    if not isinstance(config, ExperimentConfig):
        raise TypeError("ExperimentConfig required")
    try:
        # NumPy otherwise warns and continues with NaNs on overflow. Treat
        # arithmetic failures as invalid simulations, never as usable results.
        with np.errstate(over="raise", invalid="raise", divide="raise", under="ignore"):
            return _run_experiment(config)
    except FloatingPointError as exc:
        raise ValueError("oscillator arithmetic overflow or invalid state") from exc


def _run_experiment(config: ExperimentConfig) -> dict:
    cfg = config
    init_seed, train_seed, test_seed = np.random.SeedSequence(cfg.seed).spawn(3)
    init = np.random.default_rng(init_seed)
    theta = init.uniform(0, 2 * np.pi, cfg.nodes)
    omega = init.normal(0, cfg.frequency_sd, cfg.nodes)
    drive_phase = init.uniform(0, 2 * np.pi, cfg.nodes)
    _require_finite(theta, omega, drive_phase)
    mask = _ring(cfg.nodes)
    coupling = mask.astype(float) * cfg.initial_coupling

    def forcing(rng, start, count):
        t = (start + np.arange(count)) * cfg.dt
        drive = cfg.drive_amplitude * np.sin(0.17 * t[:, None] + drive_phase)
        noise = cfg.noise_sd * np.sqrt(cfg.dt) * rng.standard_normal((count, cfg.nodes))
        _require_finite(drive, noise)
        return drive, noise

    drive, noise = forcing(np.random.default_rng(train_seed), 0, cfg.train_steps)
    for d, n in zip(drive, noise):
        theta, coupling = _step(theta, coupling, mask, omega, d, n, cfg, adaptive=True)
    # Independent test RNG stream: test settings cannot change the training state.
    drive, noise = forcing(np.random.default_rng(test_seed), cfg.train_steps, cfg.test_steps)
    # The input is already in the principal interval; do not reduce a
    # potentially huge argument against the rounded float64 value of 2*pi.
    pulse = cfg.pulse_rad
    results = {}
    for name, adaptive in (("frozen", False), ("adaptive", True)):
        control, shocked = theta.copy(), theta.copy()
        shocked[0] = (shocked[0] + pulse) % (2 * np.pi)
        jc, js = coupling.copy(), coupling.copy()
        errors = [_edge_error(shocked, control, mask)]
        energy_control = [_energy_proxy(control, jc, mask)]
        energy_shock = [_energy_proxy(shocked, js, mask)]
        if adaptive:
            # Replay the *unshocked* adaptive coupling, not the shocked one.
            # Stream it one step at a time rather than retaining dense matrices.
            yc, ys = control.copy(), shocked.copy()
            y_errors = [_edge_error(ys, yc, mask)]
            y_control_energy = [_energy_proxy(yc, jc, mask)]
            y_shock_energy = [_energy_proxy(ys, jc, mask)]
        for d, n in zip(drive, noise):
            if adaptive:
                # J(t) drives this step in both replay twins. The reference
                # computes J(t+1) from its old unshocked phase below.
                yc, _ = _step(yc, jc, mask, omega, d, n, cfg, adaptive=False)
                ys, _ = _step(ys, jc, mask, omega, d, n, cfg, adaptive=False)
            control, jc = _step(control, jc, mask, omega, d, n, cfg, adaptive=adaptive)
            shocked, js = _step(shocked, js, mask, omega, d, n, cfg, adaptive=adaptive)
            if adaptive:
                if not np.array_equal(yc, control):
                    raise ValueError("unshocked yoked replay diverged from reference")
                y_errors.append(_edge_error(ys, yc, mask))
                y_control_energy.append(_energy_proxy(yc, jc, mask))
                y_shock_energy.append(_energy_proxy(ys, jc, mask))
            errors.append(_edge_error(shocked, control, mask))
            energy_control.append(_energy_proxy(control, jc, mask))
            energy_shock.append(_energy_proxy(shocked, js, mask))
        results[name] = {"edge_phase_rmse_rad": errors,
                         "mean_poststep_rmse_rad": float(np.mean(errors[1:])),
                         "control_energy_proxy": energy_control,
                         "shock_energy_proxy": energy_shock,
                         "final_control_coupling_sha256": _digest(jc),
                         "final_shock_coupling_sha256": _digest(js)}
        if adaptive:
            results["yoked"] = {
                "edge_phase_rmse_rad": y_errors,
                "mean_poststep_rmse_rad": float(np.mean(y_errors[1:])),
                "control_energy_proxy": y_control_energy,
                "shock_energy_proxy": y_shock_energy,
                "final_control_coupling_sha256": _digest(jc),
                "final_shock_coupling_sha256": _digest(jc),
            }
    return {"schema": "NTS.OscillatorAdaptationRival.v2", "synthetic_only": True,
            "config": asdict(cfg), "training_phase_sha256": _digest(theta),
            "training_coupling_sha256": _digest(coupling), "conditions": results,
            "paired_test_forcing_sha256": {"drive": _digest(drive), "noise": _digest(noise)},
            "adaptive_minus_frozen_mean_rmse_rad": (
                results["adaptive"]["mean_poststep_rmse_rad"] - results["frozen"]["mean_poststep_rmse_rad"]),
            "adaptive_minus_yoked_mean_rmse_rad": (
                results["adaptive"]["mean_poststep_rmse_rad"] - results["yoked"]["mean_poststep_rmse_rad"]),
            "yoked_minus_frozen_mean_rmse_rad": (
                results["yoked"]["mean_poststep_rmse_rad"] - results["frozen"]["mean_poststep_rmse_rad"]),
            "scientific_pass": False}
