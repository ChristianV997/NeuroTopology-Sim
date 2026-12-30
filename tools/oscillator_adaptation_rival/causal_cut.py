"""Bounded synthetic matched-twin causal cuts in a local oscillator ring."""
from __future__ import annotations

from dataclasses import asdict, dataclass, field
import json

import numpy as np

from .experiment import ExperimentConfig, _digest, _require_finite, _ring, _step


@dataclass(frozen=True)
class CausalCutConfig:
    dynamics: ExperimentConfig = field(default_factory=lambda: ExperimentConfig(
        nodes=12, train_steps=80, test_steps=32, pulse_rad=0.8))
    radius: int = 1

    def __post_init__(self):
        if not isinstance(self.dynamics, ExperimentConfig):
            raise ValueError("ExperimentConfig required")
        cfg = self.dynamics
        if cfg.nodes > 12 or cfg.train_steps > 256 or cfg.test_steps > 128:
            raise ValueError("causal cut exceeds the small simulation budget")
        if type(self.radius) is not int or not 0 <= self.radius or 2 * self.radius + 1 >= cfg.nodes:
            raise ValueError("radius must leave at least one node outside the cut")


def _cut_edges(n, radius):
    return ((radius, (radius + 1) % n), ((-radius) % n, (-radius - 1) % n))


def _sever(coupling, edges):
    for a, b in edges:
        coupling[a, b] = coupling[b, a] = 0.0
    return coupling


def _chord(touched, control):
    # Magnitude is invariant to independent 2*pi wraps of the phase chart.
    return 2 * np.abs(np.sin((touched - control) / 2))


def run_causal_cut(config: CausalCutConfig = CausalCutConfig()) -> dict:
    """Compare touched/untouched twins; cut links stay zero after every update."""
    if not isinstance(config, CausalCutConfig):
        raise TypeError("CausalCutConfig required")
    try:
        with np.errstate(over="raise", invalid="raise", divide="raise", under="ignore"):
            return _run(config)
    except FloatingPointError as exc:
        raise ValueError("nonfinite causal-cut simulation") from exc


def _run(config):
    cfg = config.dynamics
    init_seed, train_seed, test_seed = np.random.SeedSequence(cfg.seed).spawn(3)
    init = np.random.default_rng(init_seed)
    theta = init.uniform(0, 2 * np.pi, cfg.nodes)
    omega = init.normal(0, cfg.frequency_sd, cfg.nodes)
    drive_phase = init.uniform(0, 2 * np.pi, cfg.nodes)
    mask = _ring(cfg.nodes)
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
    seams = _cut_edges(cfg.nodes, config.radius)
    modes = ("adaptive", "yoked", "frozen")
    results = {}

    for topology in ("intact", "cut"):
        edges = seams if topology == "cut" else ()
        initial_j = _sever(coupling.copy(), edges)
        # Each pair is (untouched, touched); all share the same forcing.
        states = {mode: [theta.copy(), theta.copy()] for mode in modes}
        for pair in states.values():
            pair[1][0] = (pair[1][0] + cfg.pulse_rad) % (2 * np.pi)
        adaptive_j = [initial_j.copy(), initial_j.copy()]
        traces = {mode: [_chord(pair[1], pair[0]).tolist()] for mode, pair in states.items()}

        for d, n in zip(drive, noise):
            # Original mask fixes the degree denominator even at the cut.
            # The yoke uses the unshocked adaptive J(t), never J(t+1).
            reference = adaptive_j[0]
            next_j = []
            for index in (0, 1):
                states["adaptive"][index], j = _step(
                    states["adaptive"][index], adaptive_j[index], mask, omega, d, n, cfg,
                    adaptive=True)
                next_j.append(_sever(j, edges))
                states["yoked"][index], _ = _step(
                    states["yoked"][index], reference, mask, omega, d, n, cfg, adaptive=False)
                states["frozen"][index], _ = _step(
                    states["frozen"][index], initial_j, mask, omega, d, n, cfg, adaptive=False)
            adaptive_j = next_j
            if not np.array_equal(states["yoked"][0], states["adaptive"][0]):
                raise ValueError("unshocked yoked replay diverged")
            for mode, pair in states.items():
                traces[mode].append(_chord(pair[1], pair[0]).tolist())
        results[topology] = {"node_chord_response": traces}

    distance = [min(i, cfg.nodes - i) for i in range(cfg.nodes)]
    return {"schema": "NTS.OscillatorCausalCut.v1", "synthetic_only": True,
            "scientific_pass": False, "config": asdict(config), "source_node": 0,
            "cut_edges": [list(edge) for edge in seams], "ring_distance": distance,
            "outside_nodes": [i for i, d in enumerate(distance) if d > config.radius],
            "training_phase_sha256": _digest(theta), "training_coupling_sha256": _digest(coupling),
            "paired_test_forcing_sha256": {"drive": _digest(drive), "noise": _digest(noise)},
            "conditions": results}


if __name__ == "__main__":
    print(json.dumps(run_causal_cut(), allow_nan=False))
