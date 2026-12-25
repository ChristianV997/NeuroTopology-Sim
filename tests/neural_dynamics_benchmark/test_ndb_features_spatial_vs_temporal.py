"""Spatial winding/TDA and the TII stand-in answer different questions (sensor space)."""
from __future__ import annotations

import numpy as np
import pytest

from core.topology import plaquette_charge
from tools.neural_dynamics_benchmark import features as F
from tools.neural_dynamics_benchmark import generators as G
from tools.neural_dynamics_benchmark import observation as O


@pytest.fixture(scope="module")
def trial():
    p = G.PARAM_SPACE["structured_noise"]["train"][0]
    src = G.generate("structured_noise", p, 1001, 300)
    sensors = O.observe(src, O.ObservationConfig(), np.random.default_rng(0))
    return O.preprocess(sensors)  # (phase lattice, z-scored signal), both sensor space


def test_time_order_is_invisible_to_winding_but_not_to_tii(trial):
    phase, signal = trial
    perm = np.random.default_rng(1).permutation(len(phase))
    assert F.winding_features(phase[perm]) == F.winding_features(phase)  # snapshot topology
    before, after = F.tii_var1(signal), F.tii_var1(signal[perm])
    assert before["sensor_tii_var1_r2"] - after["sensor_tii_var1_r2"] > 0.2  # temporal structure destroyed


def test_sensor_arrangement_is_invisible_to_tii_but_not_to_winding(trial):
    phase, signal = trial
    sp = np.random.default_rng(2).permutation(O.SENS_N**2)
    a, b = F.tii_var1(signal), F.tii_var1(signal[:, sp])
    for k in a:
        assert a[k] == pytest.approx(b[k], abs=1e-8)
    scrambled = phase.reshape(len(phase), -1)[:, sp].reshape(phase.shape)
    assert F.winding_features(scrambled)["sensor_winding_defect_density"] > 3 * F.winding_features(phase)[
        "sensor_winding_defect_density"
    ] > 0


def test_every_candidate_generator_has_a_nondegenerate_signature():
    for name, levels in G.PARAM_SPACE.items():
        for p in levels["train"] + levels["heldout"]:
            src = G.generate(name, p, 1001, 300)
            assert src.shape == (300, G.SRC_N, G.SRC_N) and np.isfinite(src).all()
            assert src.std() == pytest.approx(1.0, abs=1e-6)


def test_geometry_field_candidate_actually_contains_phase_defects():
    for p in G.PARAM_SPACE["cgl_field"]["train"] + G.PARAM_SPACE["cgl_field"]["heldout"]:
        a = G.cgl_complex_field(p, np.random.default_rng([1001, 300, 0]), 300)
        defects = np.mean([(np.rint(plaquette_charge(np.angle(f))) != 0).sum() for f in a])
        assert defects > 0.5, (p, defects)  # source-space winding exists before observation


def test_tii_stand_in_is_pluggable_and_outputs_are_sensor_space(trial):
    phase, signal = trial
    out = F.compute_features(phase, signal, tii_fn=lambda s: {"sensor_tii_custom": float(len(s))})
    assert out["sensor_tii_custom"] == float(len(signal))
    assert all(k.startswith("sensor_") for k in out)
