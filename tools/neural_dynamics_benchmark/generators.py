"""Candidate source-activity generators.

Each generator returns a real-valued source field ``(n_samples, SRC_N, SRC_N)`` sampled at ``FS`` Hz
with unit global standard deviation, centred on a ``CARRIER_HZ`` oscillation. They differ in the
mechanism that produces spatial/temporal structure:

* ``cgl_field``            geometry/field model: complex Ginzburg-Landau spiral waves.
* ``kuramoto_network``     network/oscillator: nearest-neighbour coupled phase oscillators.
* ``delayed_common_drive`` one narrowband drive reaching every source with a position-dependent delay.
* ``structured_noise``     independent narrowband resonators, spatially smoothed (no interaction).

Parameter sets are split into ``train`` and ``heldout`` levels; the held-out levels are strictly
different values (some outside the train range), never reused for fitting.
"""
from __future__ import annotations

from typing import Callable, Dict, List, Tuple

import numpy as np
from scipy.ndimage import gaussian_filter
from scipy.signal import lfilter

FS = 100.0
CARRIER_HZ = 10.0
SRC_N = 16

Params = Dict[str, float]

PARAM_SPACE: Dict[str, Dict[str, List[Params]]] = {
    "cgl_field": {
        "train": [{"c1": 0.5, "c2": -0.5}, {"c1": 1.5, "c2": -1.0}],
        "heldout": [{"c1": 1.0, "c2": -0.8}, {"c1": 2.0, "c2": -1.2}],
    },
    "kuramoto_network": {
        "train": [{"coupling": 20.0, "spread_hz": 0.5}, {"coupling": 40.0, "spread_hz": 1.0}],
        "heldout": [{"coupling": 12.0, "spread_hz": 0.3}, {"coupling": 60.0, "spread_hz": 1.5}],
    },
    "delayed_common_drive": {
        "train": [{"delay_ms_per_cell": 1.0, "noise_ratio": 0.5}, {"delay_ms_per_cell": 2.0, "noise_ratio": 0.8}],
        "heldout": [{"delay_ms_per_cell": 0.4, "noise_ratio": 0.3}, {"delay_ms_per_cell": 3.0, "noise_ratio": 1.2}],
    },
    "structured_noise": {
        "train": [{"smooth_cells": 1.5, "resonator_q": 10.0}, {"smooth_cells": 2.5, "resonator_q": 6.0}],
        "heldout": [{"smooth_cells": 1.0, "resonator_q": 15.0}, {"smooth_cells": 3.5, "resonator_q": 4.0}],
    },
}


def _resonator(x: np.ndarray, q: float) -> np.ndarray:
    """Second-order resonator at CARRIER_HZ along axis 0 (white noise -> narrowband noise)."""
    bw = CARRIER_HZ / q
    r = float(np.exp(-np.pi * bw / FS))
    a1, a2 = 2.0 * r * np.cos(2.0 * np.pi * CARRIER_HZ / FS), -r * r
    return lfilter([1.0], [1.0, -a1, -a2], x, axis=0)


def _unit(x: np.ndarray) -> np.ndarray:
    sd = float(x.std())
    if not np.isfinite(sd) or sd == 0.0:
        raise ValueError("degenerate generator output (zero or non-finite variance)")
    return (x - x.mean()) / sd


# Lattice spacing in CGL length units. With spacing 1.0 a 16x16 periodic field relaxes to a
# defect-free uniform wave (zero winding even in source space), which would make the "geometry/field"
# candidate degenerate; 3.0 keeps persistent phase defects (checked in tests).
CGL_DX = 3.0


def cgl_complex_field(params: Params, rng: np.random.Generator, n_samples: int) -> np.ndarray:
    """Complex CGL amplitude trajectory ``(n_samples, SRC_N, SRC_N)`` (periodic boundaries)."""
    c1, c2 = float(params["c1"]), float(params["c2"])
    dt, inner, burn = 0.05, 4, 150
    a = 0.1 * (rng.standard_normal((SRC_N, SRC_N)) + 1j * rng.standard_normal((SRC_N, SRC_N)))
    out = np.empty((n_samples, SRC_N, SRC_N), dtype=complex)
    for t in range(burn + n_samples):
        for _ in range(inner):
            lap = (np.roll(a, 1, 0) + np.roll(a, -1, 0) + np.roll(a, 1, 1) + np.roll(a, -1, 1) - 4 * a) / CGL_DX**2
            a = a + dt * (a + (1 + 1j * c1) * lap - (1 + 1j * c2) * np.abs(a) ** 2 * a)
        if t >= burn:
            out[t - burn] = a
    if not np.all(np.isfinite(out)):
        raise ValueError("CGL integration diverged")
    return out


def gen_cgl_field(params: Params, rng: np.random.Generator, n_samples: int) -> np.ndarray:
    a = cgl_complex_field(params, rng, n_samples)
    carrier = np.exp(2j * np.pi * CARRIER_HZ * np.arange(n_samples) / FS)[:, None, None]
    return _unit(np.real(a * carrier))


def gen_kuramoto_network(params: Params, rng: np.random.Generator, n_samples: int) -> np.ndarray:
    coupling, spread = float(params["coupling"]), float(params["spread_hz"])
    dt, burn = 1.0 / FS, 100
    theta = rng.uniform(-np.pi, np.pi, (SRC_N, SRC_N))
    omega = 2 * np.pi * (CARRIER_HZ + spread * rng.standard_normal((SRC_N, SRC_N)))
    out = np.empty((n_samples, SRC_N, SRC_N))
    for t in range(burn + n_samples):
        pull = sum(np.sin(np.roll(theta, s, ax) - theta) for ax in (0, 1) for s in (1, -1))
        theta = theta + dt * (omega + coupling * pull)
        if t >= burn:
            out[t - burn] = np.cos(theta)
    return _unit(out)


def gen_delayed_common_drive(params: Params, rng: np.random.Generator, n_samples: int) -> np.ndarray:
    slope_ms, rho = float(params["delay_ms_per_cell"]), float(params["noise_ratio"])
    pad = 16
    drive = _unit(_resonator(rng.standard_normal(n_samples + 2 * pad), 8.0))
    direction = rng.uniform(0.0, 2 * np.pi)
    yy, xx = np.mgrid[0:SRC_N, 0:SRC_N]
    proj = (xx - (SRC_N - 1) / 2) * np.cos(direction) + (yy - (SRC_N - 1) / 2) * np.sin(direction)
    delay = (slope_ms * 1e-3 * FS * proj).reshape(-1)  # samples, |delay| < pad - 2
    pos = (np.arange(n_samples) + pad)[:, None] - delay[None, :]
    i0 = np.floor(pos).astype(int)
    frac = pos - i0
    shifted = drive[i0] * (1 - frac) + drive[i0 + 1] * frac
    private = _unit(_resonator(rng.standard_normal((n_samples, SRC_N * SRC_N)), 8.0))
    return _unit((shifted + rho * private).reshape(n_samples, SRC_N, SRC_N))


def gen_structured_noise(params: Params, rng: np.random.Generator, n_samples: int) -> np.ndarray:
    sigma, q = float(params["smooth_cells"]), float(params["resonator_q"])
    field = _resonator(rng.standard_normal((n_samples + 100, SRC_N, SRC_N)), q)[100:]
    field = np.stack([gaussian_filter(f, sigma=sigma, mode="wrap") for f in field])
    return _unit(field)


GENERATORS: Dict[str, Callable[[Params, np.random.Generator, int], np.ndarray]] = {
    "cgl_field": gen_cgl_field,
    "kuramoto_network": gen_kuramoto_network,
    "delayed_common_drive": gen_delayed_common_drive,
    "structured_noise": gen_structured_noise,
}


def generate(name: str, params: Params, seed: int, n_samples: int) -> np.ndarray:
    """Source activity for one trial. The RNG depends only on (seed, n_samples, name)."""
    if name not in GENERATORS:
        raise KeyError(f"unknown generator {name!r}; known: {sorted(GENERATORS)}")
    rng = np.random.default_rng([int(seed), int(n_samples), sorted(GENERATORS).index(name)])
    return GENERATORS[name](params, rng, int(n_samples))
