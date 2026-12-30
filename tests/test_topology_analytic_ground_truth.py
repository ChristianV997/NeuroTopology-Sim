"""Analytic ground-truth validation of core/topology.py's winding-number computation.

Constructs phase/director fields with a KNOWN, exact topological charge (a standard
validation method in the defect-detection literature -- e.g. a +1 "aster" field
theta(x,y) = atan2(y,x)) and checks that plaquette_charge/compute_Q_slice recovers it.

This exists because a naive first check (using a perfectly symmetric core offset AND not
accounting for the documented sign convention) looked like a bug. It wasn't: retesting with
realistic, non-degenerate core offsets and the documented sign convention shows the
implementation is correct for integer charges up to at least +-3 and, via the 2-theta
doubling trick, for half-integer nematic defects (+-1/2, +-3/2). That correction process is
exactly why this suite exists -- to catch real regressions without relying on a one-off
manual check.
"""
from __future__ import annotations

import numpy as np
import pytest

from core.defects import detect_defects
from core.topology import compute_Q_slice, compute_Qz, compute_nematic_defect_charge, plaquette_charge
from topo_monitor.spatial_phase import sensor_spatial_charge, spatial_winding_charge

SIGN = -1  # documented plaquette_charge convention: returns -true_charge


def _director_field(n, charge, domain_half_width=10.0, ox=0.37, oy=0.81):
    """Analytic ground-truth field with a single defect of exact `charge` at a
    deliberately non-degenerate (asymmetric) sub-pixel offset from the grid center."""
    dx = 2 * domain_half_width / n
    idxy = (np.arange(n) - n / 2 + oy) * dx
    idxx = (np.arange(n) - n / 2 + ox) * dx
    y, x = np.meshgrid(idxy, idxx, indexing="ij")
    return charge * np.arctan2(y, x)


@pytest.mark.parametrize("charge", [1.0, -1.0, 2.0, -2.0, 3.0, -3.0])
@pytest.mark.parametrize("offset", [(0.37, 0.81), (0.12, 0.63), (0.9, 0.05)])
@pytest.mark.parametrize("n", [64, 256])
def test_integer_charge_recovered(charge, offset, n):
    theta = _director_field(n, charge, ox=offset[0], oy=offset[1])
    q = compute_Q_slice(theta)
    assert q == SIGN * charge


@pytest.mark.parametrize("charge", [0.5, -0.5, 1.5, -1.5])
@pytest.mark.parametrize("offset", [(0.37, 0.81), (0.12, 0.63)])
def test_nematic_half_integer_charge_recovered(charge, offset):
    director = _director_field(256, charge, ox=offset[0], oy=offset[1])
    recovered = compute_nematic_defect_charge(director)
    assert abs(recovered - charge) < 1e-9


def test_nematic_helper_matches_manual_2theta_convention():
    """Guards against the helper silently drifting from its documented formula."""
    director = _director_field(256, 0.5, ox=0.37, oy=0.81)
    manual = SIGN * compute_Q_slice(np.mod(2 * director + np.pi, 2 * np.pi) - np.pi) / 2.0
    assert compute_nematic_defect_charge(director) == pytest.approx(manual)


def test_symmetric_offset_recovers_the_true_charge():
    """A charge-2 defect at the exact (0.5, 0.5) diagonal offset puts neighbours half
    a cycle apart. This used to read -6 because each plaquette wrapped that edge on
    its own; the edge is now wrapped once, so its two plaquettes cancel.
    """
    theta = _director_field(256, 2.0, ox=0.5, oy=0.5)
    assert compute_Q_slice(theta) == SIGN * 2


@pytest.mark.parametrize("charge", [1, -1])
@pytest.mark.parametrize("side", [8, 9, 16])
def test_core_exactly_on_a_sensor_is_counted_once(charge, side):
    """Every grid counter, over a full turn of the wave, with a sensor at the core."""
    offsets = np.arange(side) - side // 2
    x, y = np.meshgrid(offsets, offsets)
    for shift in np.linspace(-np.pi, np.pi, 65):
        theta = np.angle(np.exp(1j * (charge * np.arctan2(y, x) + shift)))
        q = plaquette_charge(theta)
        assert q.sum() == pytest.approx(SIGN * charge)
        assert np.abs(q).sum() == pytest.approx(1.0)
        field = np.exp(1j * theta)[:, :, None]
        qz, qabs = compute_Qz(field)
        assert (int(qz[0]), float(qabs[0])) == (SIGN * charge, pytest.approx(1.0))
        defects = detect_defects(field, amp_threshold=1.01)
        assert defects[:, 3].tolist() == [SIGN * charge]
        coords = np.stack((x, y), axis=-1).astype(float)
        assert spatial_winding_charge(theta, coords) == SIGN * charge


@pytest.mark.parametrize("charge", [1, -1])
def test_triangle_sensor_count_survives_a_core_on_a_sensor(charge):
    offsets = np.arange(8) - 4
    x, y = np.meshgrid(offsets, offsets)
    xyz = np.stack((x.ravel(), y.ravel(), np.zeros(x.size)), axis=1).astype(float)
    for shift in np.linspace(-np.pi, np.pi, 65):
        phases = np.angle(np.exp(1j * (charge * np.arctan2(y, x) + shift))).ravel()
        assert abs(sensor_spatial_charge(phases, xyz, coordinate_frame="grid")) == 1
