"""Sensor-space features, in three families that answer different questions.

SPATIAL snapshot topology (order-of-time free, arrangement-sensitive):
  ``sensor_winding_*``  plaquette winding of the sensor-phase lattice (``core.topology.plaquette_charge``)
  ``sensor_tda_*``      H1 persistence (ripser) of sensor snapshots lifted to (x, y, cos phase, sin phase)

TEMPORAL information (arrangement-free, order-of-time sensitive):
  ``sensor_tii_*``      TII, operational stand-in defined here.

NOTE ON TII: this repository defines no canonical "TII". The quantity below is an *operational,
sensor-space stand-in* -- one-step linear predictability of the leading sensor components
(``tii_var1_r2``) and how much of it needs cross-component lags (``tii_cross_gain``). It exists to
make the spatial-vs-temporal distinction testable and is meant to be replaced by the project's own
definition through the ``tii_fn`` argument of ``compute_features``. ``tii_var1_r2`` averages over
the six leading components, so it also falls when the signal is dominated by a single coherent
component (it mixes temporal predictability with effective dimensionality).

Invariances (checked in tests): permuting time frames leaves winding features unchanged and
destroys TII; permuting sensor identities leaves TII unchanged and changes winding.
"""
from __future__ import annotations

from typing import Callable, Dict, Optional

import numpy as np
from ripser import ripser

from core.topology import plaquette_charge

from .observation import SENS_N

N_TDA_SNAPSHOTS = 6
TII_COMPONENTS = 6

FAMILIES: Dict[str, tuple] = {
    "winding": ("sensor_winding_defect_density", "sensor_winding_net_charge_std"),
    "tda": ("sensor_tda_h1_total", "sensor_tda_h1_max"),
    "tii": ("sensor_tii_var1_r2", "sensor_tii_cross_gain"),
}
FAMILIES["spatial"] = FAMILIES["winding"] + FAMILIES["tda"]
FAMILIES["all"] = FAMILIES["spatial"] + FAMILIES["tii"]
FEATURE_NAMES = FAMILIES["all"]
# Leave-one-family-out ablations. DESCRIPTIVE ONLY: they report whether a family adds held-out
# discrimination; they are never used to select features (that would tune on the test set).
ABLATIONS: Dict[str, tuple] = {
    f"all_minus_{drop}": tuple(n for n in FAMILIES["all"] if n not in FAMILIES[drop])
    for drop in ("winding", "tda", "tii")
}


def winding_features(phase: np.ndarray) -> Dict[str, float]:
    """``phase`` is ``(T, SENS_N, SENS_N)``. Defect density = fraction of plaquettes carrying a
    non-zero integer winding; net-charge std = std over frames of the summed integer winding."""
    q = np.stack([np.rint(plaquette_charge(frame)) for frame in phase])
    return {
        "sensor_winding_defect_density": float(np.mean(q != 0)),
        "sensor_winding_net_charge_std": float(q.reshape(len(q), -1).sum(1).std()),
    }


def tda_features(phase: np.ndarray, n_snapshots: int = N_TDA_SNAPSHOTS) -> Dict[str, float]:
    yy, xx = np.mgrid[0:SENS_N, 0:SENS_N] / (SENS_N - 1)
    pos = np.stack([xx.ravel(), yy.ravel()], axis=1)
    totals, maxima = [], []
    for k in np.linspace(0, len(phase) - 1, n_snapshots).astype(int):
        th = phase[k].ravel()
        pts = np.column_stack([pos, np.cos(th), np.sin(th)])
        h1 = ripser(pts, maxdim=1)["dgms"][1]
        life = (h1[:, 1] - h1[:, 0]) if len(h1) else np.zeros(1)
        totals.append(float(life.sum()))
        maxima.append(float(life.max()))
    return {"sensor_tda_h1_total": float(np.mean(totals)), "sensor_tda_h1_max": float(np.mean(maxima))}


def tii_var1(signal: np.ndarray, k: int = TII_COMPONENTS) -> Dict[str, float]:
    """Operational TII stand-in. ``signal`` is ``(T, n_sensors)``, already z-scored."""
    u, s, _ = np.linalg.svd(signal - signal.mean(0), full_matrices=False)
    p = u[:, :k] * s[:k]
    y, z = p[1:], p[:-1]
    b, *_ = np.linalg.lstsq(z, y, rcond=None)
    var = y.var(0)
    r2_full = 1.0 - (y - z @ b).var(0) / var
    rho = (y * z).mean(0) / np.sqrt(var * z.var(0))
    r2_ar = rho**2
    return {
        "sensor_tii_var1_r2": float(r2_full.mean()),
        "sensor_tii_cross_gain": float((r2_full - r2_ar).mean()),
    }


def compute_features(
    phase: np.ndarray, signal: np.ndarray, tii_fn: Optional[Callable[[np.ndarray], Dict[str, float]]] = None
) -> Dict[str, float]:
    feats = {**winding_features(phase), **tda_features(phase), **(tii_fn or tii_var1)(signal)}
    bad = [k for k, v in feats.items() if not np.isfinite(v)]
    if bad:
        raise ValueError(f"non-finite features: {bad}")
    return feats
