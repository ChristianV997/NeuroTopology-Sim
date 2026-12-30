"""Check the repository's vortex counts on waves made by an outside generator.

WaveSpace (https://github.com/kpetras/WaveSpace, GPL-3.0-or-later) makes the
made-up waves. It is a test-only tool: install it from
``requirements-wavespace.txt``. Without it these tests skip, unless
``NTS_REQUIRE_WAVESPACE`` is set.

Known answers: a rotating wave holds one vortex; plane and target waves hold
none. ``direction`` is WaveSpace's ``WaveDirection``. The wave is
``cos(2*pi*f*t - direction * angle)``, so its counter-clockwise winding is
``-direction``.

This says nothing about recordings: the waves are clean and made up.
"""

from __future__ import annotations

import functools
import os

import numpy as np
import pytest

if not os.environ.get("NTS_REQUIRE_WAVESPACE"):
    pytest.importorskip("WaveSpace")

from WaveSpace.Simulation import SimulationFuns

from core.topology import plaquette_charge
from sciencer_d.btc_icft.level_t.spatial_topology import build_montage_phase_grid
from topo_monitor.spatial_phase import spatial_winding_charge
from validation.analytic_phase import bandpass_hilbert_phase
from validation.montage_topology import signed_defect_map, triangulate_xy

SAMPLE_RATE = 250
INTERIOR = range(125, 375)  # away from filter edge effects
SPARSE = INTERIOR[::10]
SIDES = (8, 16)

NO_VORTEX = [
    pytest.param("PlaneWave", {"WaveDirection": angle}, id=f"plane-{angle}")
    for angle in (0, 45, 90, 217)
] + [
    pytest.param("TargetWave", {"WaveDirection": d, "CenterX": 0.5, "CenterY": 0.5}, id=f"target{d:+d}")
    for d in (1, -1)
]


@functools.lru_cache(maxsize=None)
def _wave(kind: str, side: int, options: tuple):
    """Sensor positions and alpha-band phase, through the repository's own phase step."""
    extra = {} if kind == "RotatingWave" else {"SpatialFrequency": 1}
    data = SimulationFuns.simulate_signal(
        kind, 1, side, SAMPLE_RATE, 2.0, TemporalFrequency=10, **extra, **dict(options)
    )
    signals = np.asarray(data.get_data("SimulatedData"))[0]
    positions = np.asarray(data.get_channel_positions())[:, :2]
    return positions, bandpass_hilbert_phase(signals, float(SAMPLE_RATE), 8.0, 13.0)


def _full_grid(side, positions, phase, t):
    charges = plaquette_charge(phase[:, t].reshape(side, side))
    return charges.sum(), np.abs(charges).sum()


def _monitor(side, positions, phase, t):
    charge = spatial_winding_charge(
        phase[:, t].reshape(side, side),
        positions.reshape(side, side, 2),
        coordinate_frame="sensor_grid",
    )
    return charge


def _triangles(side, positions, phase, t):
    found = signed_defect_map(
        phase[:, t], positions, triangulate_xy(positions), amp_vec=None, amp_quantile=None
    )["signed_winding"]
    return found.sum(), np.abs(found).sum()


def _interpolated(side, positions, phase, t):
    names = [str(i) for i in range(len(positions))]
    points = {name: (x, y, 0.0) for name, (x, y) in zip(names, positions)}
    charges = plaquette_charge(build_montage_phase_grid(names, points, phase[:, t], grid_size=24))
    return charges.sum(), np.abs(charges).sum()


@pytest.mark.parametrize("side", SIDES)
@pytest.mark.parametrize("direction", [1, -1])
def test_triangle_and_interpolated_counts_find_the_one_vortex(side, direction):
    positions, phase = _wave("RotatingWave", side, (("WaveDirection", direction),))
    for t in SPARSE:
        assert _triangles(side, positions, phase, t) == pytest.approx((-direction, 1))
        assert _interpolated(side, positions, phase, t) == pytest.approx((-direction, 1))


@pytest.mark.parametrize("side", SIDES)
@pytest.mark.parametrize("direction", [1, -1])
def test_full_grid_and_monitor_counts_find_it_in_every_sample(side, direction):
    # WaveSpace puts the vortex centre exactly on a sensor, so two neighbours are
    # half a cycle apart. The count must not drop to 0 or double there.
    positions, phase = _wave("RotatingWave", side, (("WaveDirection", direction),))
    for t in INTERIOR:
        # Counter-clockwise positive, the same answer as the triangle count.
        assert _full_grid(side, positions, phase, t) == pytest.approx((-direction, 1))
        assert _monitor(side, positions, phase, t) == pytest.approx(-direction)


@pytest.mark.parametrize("side", SIDES)
@pytest.mark.parametrize("kind, options", NO_VORTEX)
def test_no_vortex_is_invented_in_plane_or_target_waves(side, kind, options):
    positions, phase = _wave(kind, side, tuple(sorted(options.items())))
    for t in SPARSE:
        for count in (_full_grid, _triangles, _interpolated):
            assert count(side, positions, phase, t) == pytest.approx((0, 0), abs=1e-9)
        assert _monitor(side, positions, phase, t) == pytest.approx(0, abs=1e-9)
