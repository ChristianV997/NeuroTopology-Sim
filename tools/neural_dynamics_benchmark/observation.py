"""One source-to-observation pipeline shared by every candidate generator.

source field -> Gaussian leadfield blur onto a sensor lattice -> sensor z-score -> additive white
sensor noise -> optional fault (dead channels) -> interpolation of flat channels -> de-mean/z-score
-> band-pass + Hilbert phase. All outputs are SENSOR-SPACE; nothing is mapped back to sources.

Perturbations are observation-side only and are used only on held-out trials.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Dict, Tuple

import numpy as np

from validation.analytic_phase import bandpass_hilbert_phase

from .generators import FS, SRC_N

SENS_N = 8
BAND_HZ = (8.0, 12.0)
TRIM = 50  # samples dropped at each end to remove filter edge effects

NOMINAL = "nominal"
PERTURBATIONS: Dict[str, Dict[str, float]] = {
    NOMINAL: {},
    "noise_x3": {"noise_scale": 3.0},
    "blur_mismatch": {"blur_sigma": 2.5},
    "dead_channels": {"dead_frac": 0.125},
}


@dataclass(frozen=True)
class ObservationConfig:
    blur_sigma: float = 1.5  # leadfield width, source-cell units
    noise_std: float = 0.5  # relative to unit-variance sensor signal
    noise_scale: float = 1.0
    dead_frac: float = 0.0

    def with_perturbation(self, name: str) -> "ObservationConfig":
        if name not in PERTURBATIONS:
            raise KeyError(f"unknown perturbation {name!r}; known: {sorted(PERTURBATIONS)}")
        kw = {**self.__dict__, **PERTURBATIONS[name]}
        return ObservationConfig(**kw)


def leadfield(blur_sigma: float) -> np.ndarray:
    """(SENS_N**2, SRC_N**2) row-normalised Gaussian mixing from source cells to sensors."""
    centres = (np.arange(SENS_N) + 0.5) * SRC_N / SENS_N - 0.5
    sy, sx = np.meshgrid(centres, centres, indexing="ij")
    gy, gx = np.mgrid[0:SRC_N, 0:SRC_N]
    d2 = (sy.reshape(-1, 1) - gy.reshape(1, -1)) ** 2 + (sx.reshape(-1, 1) - gx.reshape(1, -1)) ** 2
    lf = np.exp(-d2 / (2.0 * blur_sigma**2))
    return lf / lf.sum(axis=1, keepdims=True)


def observe(source: np.ndarray, cfg: ObservationConfig, rng: np.random.Generator) -> np.ndarray:
    """Sensor time series ``(T, SENS_N**2)`` from a source field ``(T, SRC_N, SRC_N)``."""
    t = source.shape[0]
    sensors = source.reshape(t, -1) @ leadfield(cfg.blur_sigma).T
    sensors = (sensors - sensors.mean(0)) / sensors.std(0)
    sensors = sensors + cfg.noise_std * cfg.noise_scale * rng.standard_normal(sensors.shape)
    n_dead = int(round(cfg.dead_frac * sensors.shape[1]))
    if n_dead:
        sensors[:, rng.choice(sensors.shape[1], size=n_dead, replace=False)] = 0.0
    return sensors


def _interpolate_flat(sensors: np.ndarray) -> np.ndarray:
    flat = np.flatnonzero(sensors.std(0) < 1e-12)
    if flat.size == 0:
        return sensors
    out = sensors.copy()
    alive = np.setdiff1d(np.arange(sensors.shape[1]), flat)
    for c in flat:
        i, j = divmod(int(c), SENS_N)
        nbr = [a * SENS_N + b for a, b in ((i - 1, j), (i + 1, j), (i, j - 1), (i, j + 1))
               if 0 <= a < SENS_N and 0 <= b < SENS_N and a * SENS_N + b in alive]
        out[:, c] = sensors[:, nbr if nbr else alive].mean(1)
    return out


def preprocess(sensors: np.ndarray) -> Tuple[np.ndarray, np.ndarray]:
    """Return ``(phase, signal)``: sensor-space phase lattice ``(T', SENS_N, SENS_N)`` in (-pi, pi]
    and the matching z-scored sensor signal ``(T', SENS_N**2)``."""
    x = _interpolate_flat(np.asarray(sensors, dtype=float))
    x = (x - x.mean(0)) / x.std(0)
    phase = bandpass_hilbert_phase(x.T, FS, BAND_HZ[0], BAND_HZ[1])[:, TRIM:-TRIM]
    signal = x[TRIM:-TRIM]
    return phase.T.reshape(-1, SENS_N, SENS_N), signal
