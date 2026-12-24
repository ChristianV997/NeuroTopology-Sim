"""Bounded synthetic two-pulse interaction experiment; no data or network."""
from __future__ import annotations

from dataclasses import asdict, dataclass, field
from hashlib import sha256
import json
import math

import numpy as np

from .experiment import ExperimentConfig, _require_finite, _ring, _step


@dataclass(frozen=True)
class TwoPulseConfig:
    """The base pulse_rad is A; B is applied to node 1, A to node 0."""

    dynamics: ExperimentConfig = field(default_factory=lambda: ExperimentConfig(
        train_steps=80, test_steps=32, pulse_rad=0.8))
    gap: int = 4
    amplitude_b: float = -0.7

    def __post_init__(self):
        if not isinstance(self.dynamics, ExperimentConfig):
            raise ValueError("ExperimentConfig required")
        if (self.dynamics.nodes > 12 or self.dynamics.train_steps > 256
                or self.dynamics.test_steps > 128):
            raise ValueError("two-pulse experiment exceeds its small simulation budget")
        if type(self.gap) is not int or not 0 <= self.gap < self.dynamics.test_steps:
            raise ValueError("gap must be a test-step index")
        if (type(self.amplitude_b) not in (int, float)
                or not -math.pi <= self.amplitude_b <= math.pi):
            raise ValueError("amplitude_b must be finite and in [-pi, pi]")


def _edges(mask):
    return np.where(np.triu(mask, 1))


def _edge_lift(theta, edges):
    a, b = edges
    return theta[b] - theta[a]


def _advance(theta, coupling, mask, omega, drive, noise, cfg, *, adaptive, linear):
    # Test phases are continuous lifts. Do not wrap the observable: wrapping
    # would itself introduce nonlinear interactions in the linear control.
    delta = theta[None, :] - theta[:, None]
    interaction = delta if linear else np.sin(delta)
    drift = cfg.dt * (omega + drive + (coupling * interaction).sum(axis=1) / mask.sum(axis=1))
    increment = drift + noise
    _require_finite(drift, noise, increment)
    if any(np.any(np.abs(v) > math.pi) for v in (drift, noise, increment)):
        raise ValueError("unresolved phase increment")
    updated = theta + increment
    if adaptive:
        coupling = np.where(mask, np.clip(
            coupling + cfg.dt * cfg.learning_rate * (np.cos(delta) - coupling),
            0, cfg.max_coupling), 0.)
    _require_finite(updated, coupling)
    return updated, coupling


def _rms(vector):
    return float(np.sqrt(np.mean(vector ** 2)))


def run_two_pulse(config: TwoPulseConfig = TwoPulseConfig()) -> dict:
    """Compare timing-matched factorial interactions under paired forcing."""
    if not isinstance(config, TwoPulseConfig):
        raise TypeError("TwoPulseConfig required")
    try:
        with np.errstate(over="raise", invalid="raise", divide="raise", under="ignore"):
            return _run(config)
    except FloatingPointError as exc:
        raise ValueError("nonfinite two-pulse simulation") from exc


def _run(config):
    cfg = config.dynamics
    init_seed, train_seed, test_seed = np.random.SeedSequence(cfg.seed).spawn(3)
    init = np.random.default_rng(init_seed)
    theta = init.uniform(0, 2 * np.pi, cfg.nodes)
    omega = init.normal(0, cfg.frequency_sd, cfg.nodes)
    drive_phase = init.uniform(0, 2 * np.pi, cfg.nodes)
    mask = _ring(cfg.nodes)
    edges = _edges(mask)
    coupling = mask.astype(float) * cfg.initial_coupling
    _require_finite(theta, omega, drive_phase)

    def forcing(seed, start, count):
        times = (start + np.arange(count)) * cfg.dt
        drive = cfg.drive_amplitude * np.sin(0.17 * times[:, None] + drive_phase)
        noise = cfg.noise_sd * np.sqrt(cfg.dt) * np.random.default_rng(seed).standard_normal(
            (count, cfg.nodes))
        _require_finite(drive, noise)
        return drive, noise

    for drive, noise in zip(*forcing(train_seed, 0, cfg.train_steps)):
        theta, coupling = _step(theta, coupling, mask, omega, drive, noise, cfg, adaptive=True)
    drive, noise = forcing(test_seed, cfg.train_steps, cfg.test_steps)

    # Each symbol names the pulse at its event slot; 0 is a no-op. Both
    # orders have their own time-matched single-pulse controls.
    schedules = ("AB", "BA", "A0", "0B", "B0", "0A", "00")
    modes = ("adaptive", "yoked", "frozen", "linear")
    states = {mode: {s: theta.copy() for s in schedules} for mode in modes}
    weights = {s: coupling.copy() for s in schedules}
    traces = {mode: {key: [] for key in
                     ("ab_interaction_rms", "ba_interaction_rms", "order_interaction_rms",
                      "raw_order_rms")} for mode in modes}
    vector_difference = {key: [] for key in ("ab", "ba", "order")}

    for t, (d, n) in enumerate(zip(drive, noise)):
        for mode in modes:
            for s in schedules:
                for slot, when in enumerate((0, config.gap)):
                    if t == when:
                        symbol = s[slot]
                        if symbol == "A":
                            states[mode][s][0] += cfg.pulse_rad
                        elif symbol == "B":
                            states[mode][s][1] += config.amplitude_b
        # Snapshot J_00(t) before *any* update; yokes never use shocked J.
        reference = weights["00"]
        next_weights = {}
        interactions = {}
        for mode in modes:
            for s in schedules:
                j = weights[s] if mode == "adaptive" else reference if mode == "yoked" else coupling
                states[mode][s], new_j = _advance(
                    states[mode][s], j, mask, omega, d, n, cfg,
                    adaptive=mode == "adaptive", linear=mode == "linear")
                if mode == "adaptive":
                    next_weights[s] = new_j
            v = {s: _edge_lift(states[mode][s], edges) for s in schedules}
            ab = v["AB"] - v["A0"] - v["0B"] + v["00"]
            ba = v["BA"] - v["B0"] - v["0A"] + v["00"]
            if mode in ("adaptive", "yoked"):
                interactions[mode] = {"ab": ab, "ba": ba, "order": ab - ba}
            for key, value in (("ab_interaction_rms", ab), ("ba_interaction_rms", ba),
                               ("order_interaction_rms", ab - ba),
                               ("raw_order_rms", v["AB"] - v["BA"])):
                traces[mode][key].append(_rms(value))
        for key in vector_difference:
            vector_difference[key].append(_rms(
                interactions["adaptive"][key] - interactions["yoked"][key]))
        weights = next_weights
    return {"schema": "NTS.OscillatorTwoPulse.v1", "synthetic_only": True,
            "scientific_pass": False, "config": asdict(config),
            "paired_test_forcing_sha256": {
                "drive": sha256(drive.astype("<f8", copy=False).tobytes()).hexdigest(),
                "noise": sha256(noise.astype("<f8", copy=False).tobytes()).hexdigest()},
            "gap": config.gap,
            "amplitude_a": cfg.pulse_rad, "amplitude_b": config.amplitude_b,
            "traces": traces,
            "adaptive_yoked_vector_difference_rms": vector_difference,
            "post_second_adaptive_yoked_vector_difference_rms": {
                key: _rms(np.asarray(values[config.gap:]))
                for key, values in vector_difference.items()},
            "mean_post_second_step_rms": {
                mode: {key: float(np.mean(values[config.gap:])) for key, values in trace.items()}
                for mode, trace in traces.items()}}


if __name__ == "__main__":
    import argparse
    from dataclasses import replace

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--simultaneous", action="store_true", help="apply both pulses at step 0")
    args = parser.parse_args()
    config = TwoPulseConfig()
    if args.simultaneous:
        config = replace(config, gap=0)
    print(json.dumps(run_two_pulse(config), allow_nan=False))
