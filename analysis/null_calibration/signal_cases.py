"""Synthetic nulls, known effects and adapters for each covered measurement."""

from __future__ import annotations

import numpy as np

from .signal_harness import Case

FS, N_T, N_CH = 128.0, 512, 6
_TAU = 2 * np.pi


# ── multichannel time series ────────────────────────────────────────────────

def white(rng, n_ch=N_CH, n_t=N_T):
    return rng.standard_normal((n_ch, n_t))


def ar1(phi, n_ch=N_CH, n_t=N_T):
    def generate(rng):
        noise = rng.standard_normal((n_ch, n_t))
        out = np.empty_like(noise)
        out[:, 0] = noise[:, 0] / np.sqrt(1 - phi * phi)
        for t in range(1, n_t):
            out[:, t] = phi * out[:, t - 1] + noise[:, t]
        return out
    return generate


def _rhythm_phase(rng, n_t=N_T, hz=10.0, jitter=0.15):
    return _TAU * hz * np.arange(n_t) / FS + np.cumsum(jitter * rng.standard_normal(n_t)) + rng.uniform(0, _TAU)


def pink(rng):
    spectrum = np.fft.rfft(rng.standard_normal((N_CH, N_T)))
    bins = np.maximum(np.arange(spectrum.shape[1]), 1)
    return np.fft.irfft(spectrum / np.sqrt(bins), N_T)


def independent_rhythms(rng, n_t=N_T):
    """Channels oscillate at the same frequency but share nothing."""
    tones = np.stack([np.cos(_rhythm_phase(rng, n_t)) for _ in range(N_CH)])
    return 2.0 * tones + 0.5 * rng.standard_normal((N_CH, n_t))


def lagged(strength):
    """One shared rhythm reaching each channel with a consistent phase lag."""
    def generate(rng):
        phase = _rhythm_phase(rng)
        tones = np.stack([np.cos(phase - i * np.pi / 10) for i in range(N_CH)])
        return strength * tones + rng.standard_normal((N_CH, N_T))
    return generate


def zero_lag(strength):
    """A common source reaching every channel instantly (volume conduction)."""
    def generate(rng):
        return strength * np.tile(rng.standard_normal(N_T), (N_CH, 1)) + rng.standard_normal((N_CH, N_T))
    return generate


def quadratic_triad(strength):
    def generate(rng):
        x = rng.standard_normal((3, N_T))
        x[2] += strength * x[0] * x[1]
        return x
    return generate


def am_tone(depth):
    def generate(rng):
        t = np.arange(N_T) / FS
        x = (1 + depth * np.cos(_TAU * 1.0 * t + rng.uniform(0, _TAU))) * rng.standard_normal(N_T)
        return x[None, :]
    return generate


def _phases_of(generator):
    from scipy.signal import hilbert
    return lambda rng: np.angle(hilbert(generator(rng), axis=1))


def _offdiag(matrix):
    matrix = np.asarray(matrix, dtype=float)
    return float(matrix[~np.eye(matrix.shape[0], dtype=bool)].mean())


def _finite_min(values):
    """Smallest value, refusing non-finite entries. min() over a list containing NaN
    depends on entry order, so a NaN could silently change the verdict."""
    values = list(values)
    if not all(np.isfinite(v) for v in values):
        raise ValueError("non-finite entry in a matrix output")
    return min(values)


def _matrix_mean(fn, x):
    return _offdiag(fn(x))


def _plv_like(name, target, *, phase_input=False, lag_only=False):
    wrap = _phases_of if phase_input else (lambda g: g)
    # The first null sets the threshold. White noise gives one that every
    # autocorrelated input clears, so calibrate on coloured noise instead.
    nulls = {k: wrap(g) for k, g in (("ar1_0.95", ar1(0.95)), ("white", white), ("pink", pink),
                                     ("ar1_0.99", ar1(0.99)), ("independent_rhythms", independent_rhythms))}
    common = {"common_source": wrap(zero_lag(1.0))}
    if lag_only:  # these claim immunity to zero-lag mixing, so it is a null for them
        nulls.update(common)
    return Case(
        name, target, _matrix_mean, nulls=nulls,
        effects={f"snr_{s}": wrap(lagged(s)) for s in (0.25, 0.5, 1.0)},
        confounds={} if lag_only else common,
    )


# ── connectivity graphs ─────────────────────────────────────────────────────

def _plv(x):
    from scipy.signal import hilbert
    z = np.exp(1j * np.angle(hilbert(x, axis=1)))
    return np.abs(z @ z.conj().T) / x.shape[1]


def chance_plv(rng):
    return _plv(white(rng, 8))


def short_record_plv(rng):
    return _plv(np.stack([np.cos(_rhythm_phase(rng, 64)) for _ in range(8)]) + rng.standard_normal((8, 64)))


def ring_plv(noise, n=8):
    """Neighbours on a ring are strongly locked, everyone else weakly: one loop."""
    def generate(rng):
        m = np.full((n, n), 0.2)
        for i in range(n):
            m[i, (i + 1) % n] = m[(i + 1) % n, i] = 0.8
        jitter = noise * rng.standard_normal((n, n))
        m = np.clip(m + (jitter + jitter.T) / np.sqrt(2), 0, 1)
        np.fill_diagonal(m, 1.0)
        return m
    return generate


def lattice_adjacency(shape):
    def generate(rng):
        index = np.arange(np.prod(shape)).reshape(shape)
        m = np.eye(index.size)
        for axis in range(len(shape)):
            for a, b in zip(index.ravel(), np.roll(index, 1, axis=axis).ravel()):
                m[a, b] = m[b, a] = 1.0
        return m
    return generate


def _graph_case(name, target, score, *, rule=None):
    return Case(
        name, target, score, rule=rule,
        nulls={"chance_plv": chance_plv, "short_record_plv": short_record_plv},
        effects={f"ring_noise_{s}": ring_plv(s) for s in (0.2, 0.1, 0.02)},
    )


def _max_persistence(diagram):
    d = np.asarray(diagram, dtype=float).reshape(-1, 2)
    d = d[np.isfinite(d[:, 1])]
    return float((d[:, 1] - d[:, 0]).max()) if len(d) else 0.0


# ── directed coupling ───────────────────────────────────────────────────────

def var_pair(coupling, own=0.5, n_t=200, n_ch=2):
    """Channel 1 drives channel 0 with a one-sample delay."""
    def generate(rng):
        e = rng.standard_normal((n_ch, n_t))
        x = np.zeros_like(e)
        for t in range(1, n_t):
            x[:, t] = own * x[:, t - 1] + e[:, t]
            x[0, t] += coupling * x[1, t - 1]
        return x
    return generate


def common_driver(rng, n_t=200):
    z = rng.standard_normal(n_t + 2)
    return np.stack([z[:n_t], z[1:n_t + 1]]) + 0.5 * rng.standard_normal((2, n_t))


# ── phase grids, fields and loops ───────────────────────────────────────────

GRID = 16


def _angle_about(x0, y0):
    y, x = np.mgrid[0:GRID, 0:GRID].astype(float)
    return np.arctan2(y - y0, x - x0)


def smooth_phase(sigma):
    def generate(rng):
        y, x = np.mgrid[0:GRID, 0:GRID].astype(float)
        a, b = rng.uniform(-0.3, 0.3, size=2)
        return np.angle(np.exp(1j * (a * x + b * y + sigma * rng.standard_normal((GRID, GRID)))))
    return generate


def uniform_phase(rng):
    return rng.uniform(-np.pi, np.pi, (GRID, GRID))


def vortex(sigma, winding=1.0):
    def generate(rng):
        x0, y0 = rng.uniform(5.5, 9.5, size=2)
        theta = winding * _angle_about(x0, y0) + sigma * rng.standard_normal((GRID, GRID))
        return np.angle(np.exp(1j * theta))
    return generate


def dipole(sigma):
    def generate(rng):
        dy = rng.uniform(-1, 1)
        theta = _angle_about(4.5, 7.5 + dy) - _angle_about(10.5, 7.5 + dy)
        return np.angle(np.exp(1j * (theta + sigma * rng.standard_normal((GRID, GRID)))))
    return generate


def _field(phase_generator, depth=4):
    return lambda rng: np.stack([np.exp(1j * phase_generator(rng)) for _ in range(depth)], axis=2)


def _vortex_with_dipoles(rng):
    theta = _angle_about(7.5, 7.5)
    for x0, y0 in ((2.5, 2.5), (11.5, 2.5), (2.5, 11.5), (11.5, 11.5)):
        theta = theta + _angle_about(x0, y0) - _angle_about(x0 + 2, y0)
    return np.stack([np.exp(1j * (theta + 0.1 * rng.standard_normal(theta.shape))) for _ in range(4)], axis=2)


def complex_noise_field(rng):
    z = rng.standard_normal((GRID, GRID, 4)) + 1j * rng.standard_normal((GRID, GRID, 4))
    return z / np.sqrt(2)


def cored_vortex_field(sigma):
    """A vortex line whose core amplitude is below detect_defects' default 0.2."""
    def generate(rng):
        x0, y0 = rng.integers(5, 10, size=2) + 0.5
        y, x = np.mgrid[0:GRID, 0:GRID].astype(float)
        # detect_defects treats axis 0 as x; a single vortex is symmetric in that choice
        amp = np.tanh(np.hypot(x - x0, y - y0) / 4.0)
        slices = [amp * np.exp(1j * (np.arctan2(y - y0, x - x0) + sigma * rng.standard_normal(x.shape)))
                  for _ in range(4)]
        return np.stack(slices, axis=2)
    return generate


def loop_phases(winding):
    """Three phases around a triangle that advance by ``winding`` full turns."""
    def generate(rng):
        base = rng.uniform(0, _TAU)
        theta = base + winding * np.arange(3) * _TAU / 3 + 0.2 * rng.standard_normal(3)
        return np.angle(np.exp(1j * theta))
    return generate


_D0 = np.array([[-1, 1, 0], [0, -1, 1], [1, 0, -1]])
_D1 = np.array([[1, 1, 1]])


def _loop_case(name, target, score, sign=1, note=""):
    return Case(
        name, target, score, tolerance=0.25, note=note,
        recovery={f"winding_{w:+d}": (loop_phases(w), float(sign * w)) for w in (1, -1, 0)},
    )


def _grid_case(name, target, score, effects, *, rule=0.5, nulls=None, note=""):
    return Case(
        name, target, score, rule=rule, note=note,
        nulls=nulls or {"smooth_noisy": smooth_phase(0.3), "uniform_random": uniform_phase},
        effects=effects,
    )


_VORTICES = {f"vortex_noise_{s}": vortex(s) for s in (1.2, 0.8, 0.3)}
_DIPOLES = {f"dipole_noise_{s}": dipole(s) for s in (1.2, 0.8, 0.3)}


def _sensors():
    k = np.arange(32) + 0.5
    r, a = np.sqrt(k / 32), k * np.pi * (3 - np.sqrt(5))
    return np.c_[r * np.cos(a), r * np.sin(a)]


def sensor_phases(kind, sigma):
    def generate(rng):
        xy = _sensors()
        if kind == "uniform":
            return rng.uniform(-np.pi, np.pi, len(xy))
        base = np.arctan2(xy[:, 1] - 0.07, xy[:, 0] - 0.03) if kind == "vortex" else 1.5 * xy[:, 0]
        return np.angle(np.exp(1j * (base + sigma * rng.standard_normal(len(xy)))))
    return generate


def _sensor_charge(fn, phase):
    from validation.montage_topology import triangulate_xy
    xy = _sensors()
    return abs(float(fn(phase, xy, triangulate_xy(xy))["Q"]))


def _f_dress(fn, psi):
    from core.topology import compute_Qz
    return fn(*compute_Qz(psi))


# ── perturbation, behaviour, inference ──────────────────────────────────────

TIMES_MS = np.arange(-500.0, 400.0, 4.0)


def evoked(strength, *, ongoing=0.0):
    """Trial-averaged response: noise, plus three spatial components after t=0."""
    def generate(rng):
        n_ch = 16
        x = rng.standard_normal((n_ch, len(TIMES_MS)))
        t = np.clip(TIMES_MS, 0, None) / 1000.0
        after = TIMES_MS >= 0
        for hz, peak in ((4.0, 0.05), (9.0, 0.12), (15.0, 0.2)):
            wave = after * np.sin(_TAU * hz * t) * np.exp(-((t - peak) / 0.07) ** 2)
            x += strength * np.outer(rng.standard_normal(n_ch), wave)
        if ongoing:
            phase = _TAU * 10 * TIMES_MS / 1000.0 + rng.uniform(0, _TAU)
            x += ongoing * np.outer(rng.standard_normal(n_ch), np.sin(phase))
        return x
    return generate


def yes_no_trials(d_prime, n=80, bias=0.0):
    def generate(rng):
        from tools.behavioral_measurement.measurement import BinaryTrial
        targets = np.arange(n) % 2 == 0
        evidence = rng.standard_normal(n) + d_prime * (targets - 0.5)
        return [BinaryTrial(bool(t), bool(e > bias)) for t, e in zip(targets, evidence)]
    return generate


def paired(shift, *, scale_b=1.0, skewed=False, n=24):
    def generate(rng):
        draw = (lambda: rng.exponential(1.0, n)) if skewed else (lambda: rng.standard_normal(n))
        return draw() + shift, scale_b * draw()
    return generate


def _p_case(name, target, score):
    """Cases whose own rule is p < 0.05 (score is minus the p-value)."""
    return Case(
        name, target, score, rule=-0.05,
        nulls={"normal": paired(0), "unequal_variance": paired(0, scale_b=4.0), "skewed": paired(0, skewed=True)},
        effects={f"shift_{s}": paired(s) for s in (0.3, 0.8, 1.5)},
    )


# ── recovery inputs ─────────────────────────────────────────────────────────

def power_law(chi, n=4096):
    def generate(rng):
        spectrum = np.fft.rfft(rng.standard_normal(n))
        f = np.fft.rfftfreq(n, 1 / FS)
        spectrum[1:] *= f[1:] ** (-chi / 2)
        spectrum[0] = 0
        return np.fft.irfft(spectrum, n)
    return generate


def alpha_tone(amplitude):
    def generate(rng):
        t = np.arange(N_T) / FS
        return amplitude * np.cos(_TAU * 10 * t + rng.uniform(0, _TAU)) + 0.05 * rng.standard_normal((2, N_T))
    return generate


def tone_with_truth(noise):
    def generate(rng):
        phase = _TAU * 10 * np.arange(1000) / 1000.0 + rng.uniform(0, _TAU)
        return np.cos(phase) + noise * rng.standard_normal(1000), phase
    return generate


def _phase_error(fn, data):
    signal, truth = data
    estimate = fn(signal, fs=1000.0).phase
    return float(np.mean(np.abs(np.angle(np.exp(1j * (estimate - truth))))[100:-100]))


def rotating_walk(omega, n=2000):
    def generate(rng):
        c, s = np.cos(omega), np.sin(omega)
        step = 0.95 * np.array([[c, -s], [s, c]])
        x = np.zeros((n, 2))
        for t in range(1, n):
            x[t] = step @ x[t - 1] + rng.standard_normal(2)
        return x
    return generate


def _mean_coherence(fn, x):
    out = fn(x, FS)
    band = (out["freqs"] >= 8) & (out["freqs"] <= 12)
    return _offdiag(out["coherence"][:, :, band].mean(axis=2))


# ── registry ────────────────────────────────────────────────────────────────

def all_cases() -> list[Case]:
    ct = "analysis.connectivity_topology"
    probes = "tools.higher_order_validation.probes"
    cases = [
        # pairwise connectivity
        _plv_like("plv", f"{ct}:compute_plv"),
        _plv_like("fast_plv_matrix", "core.topological_filtration:fast_plv_matrix", phase_input=True),
        _plv_like("pli", f"{ct}:compute_pli", lag_only=True),
        _plv_like("wpli", f"{ct}:compute_wpli", lag_only=True),
        Case("mean_network_connectivity", "dual_engine.bold_phase_topology:mean_network_connectivity",
             lambda fn, x: fn(x, np.arange(N_CH) < 3, np.arange(N_CH) >= 3),
             nulls={"white": white, "ar1_0.95": ar1(0.95)},
             effects={f"common_{s}": zero_lag(s) for s in (0.1, 0.25, 0.6)}),
        Case("coherence_spectrum_alpha", "dual_engine.spectral_tda:coherence_spectrum", _mean_coherence,
             nulls={"white": white, "ar1_0.95": ar1(0.95), "independent_rhythms": independent_rhythms},
             effects={f"snr_{s}": lagged(s) for s in (0.1, 0.25, 0.6)},
             confounds={"common_source": zero_lag(1.0)}),
        Case("pairwise_mean_abs_corr", f"{probes}:pairwise_mean_abs_corr", lambda fn, x: fn(x),
             nulls={"white": white, "ar1_0.95": ar1(0.95)},
             effects={f"common_{s}": zero_lag(s) for s in (0.1, 0.25, 0.6)}),
        Case("max_abs_pairwise_corr", f"{probes}:max_abs_pairwise_corr", lambda fn, x: fn(x),
             nulls={"white": white, "ar1_0.95": ar1(0.95)},
             effects={f"common_{s}": zero_lag(s) for s in (0.1, 0.25, 0.6)}),
        Case("surrogate_pairwise_gate", f"{probes}:surrogate_pairwise_gate",
             lambda fn, x: -fn(x)["null_p_engineering"], rule=-0.05,
             nulls={"white": white, "ar1_0.95": ar1(0.95)},
             effects={f"common_{s}": zero_lag(s) for s in (0.1, 0.25, 0.6)}),
        Case("max_abs_triadic_moment", f"{probes}:max_abs_triadic_moment", lambda fn, x: fn(x),
             nulls={"white": lambda rng: white(rng, 3), "ar1_0.95": ar1(0.95, 3)},
             effects={f"quadratic_{s}": quadratic_triad(s) for s in (0.1, 0.3, 0.8)}),
        Case("lag1_mean_abs_acf", f"{probes}:lag1_mean_abs_acf", lambda fn, x: fn(x),
             nulls={"white": white}, effects={f"ar1_{p}": ar1(p) for p in (0.05, 0.1, 0.3)}),
        # synchrony
        Case("kuramoto_R_mean", "validation.analytic_phase:kuramoto_order_metrics",
             lambda fn, x: fn(x)["R_mean"],
             nulls={"white": _phases_of(white), "independent_rhythms": _phases_of(independent_rhythms)},
             effects={f"snr_{s}": _phases_of(lagged(s)) for s in (0.25, 0.5, 1.0)}),
        Case("kuramoto_metastability", "validation.analytic_phase:kuramoto_order_metrics",
             lambda fn, x: fn(x)["metastability"],
             nulls={"white": _phases_of(white), "independent_rhythms": _phases_of(independent_rhythms)},
             effects={f"switching_snr_{s}": _phases_of(
                 lambda rng, s=s: np.concatenate([lagged(s)(rng)[:, :256], white(rng)[:, :256]], axis=1))
                 for s in (0.5, 1.0, 3.0)},
             confounds={"constant_coupling": _phases_of(lagged(1.0))}),
        Case("phase_order_parameter", "dual_engine.action_auditor:order_parameter", lambda fn, x: fn(x)[0],
             nulls={"uniform_random": uniform_phase},
             effects={f"von_mises_{k}": (lambda rng, k=k: rng.vonmises(0, k, (GRID, GRID))) for k in (0.1, 0.2, 0.5)}),
        Case("phase_coherence_matrix", "sim.pitnn.empirical_pipeline:phase_coherence_matrix",
             lambda fn, x: _offdiag(fn(x).mean(axis=0)),
             nulls={name: (lambda rng, g=g: _phases_of(g)(rng).T)
                    for name, g in (("white", white), ("independent_rhythms", independent_rhythms))},
             effects={f"snr_{s}": (lambda rng, s=s: _phases_of(lagged(s))(rng).T) for s in (0.25, 0.5, 1.0)}),
        # directed coupling
        Case("granger_pair", f"{ct}:compute_granger_causality",
             lambda fn, x: -fn(x[0], x[1])["min_p_value"], rule=-0.05,
             nulls={"independent_white": var_pair(0.0, own=0.0), "independent_ar1": var_pair(0.0, own=0.9)},
             effects={f"coupling_{c}": var_pair(c) for c in (0.1, 0.2, 0.4)},
             confounds={"common_driver": common_driver}),
        Case("granger_matrix_any_pair", f"{ct}:compute_granger_causality_matrix",
             lambda fn, x: -_finite_min(fn(x).values()), rule=-0.05,
             nulls={"independent_white": var_pair(0.0, own=0.0, n_ch=4)},
             effects={f"coupling_{c}": var_pair(c, n_ch=4) for c in (0.1, 0.2, 0.4)}),
        # graph topology
        _graph_case("graph_beta1", f"{ct}:compute_graph_beta1", lambda fn, x: fn(x), rule=0.5),
        _graph_case("beta1", f"{ct}:compute_beta1", lambda fn, x: fn(x), rule=0.5),
        _graph_case("persistence_diagram_h1", f"{ct}:compute_persistence_diagram",
                    lambda fn, x: _max_persistence(fn(x)[1])),
        _graph_case("pruned_persistence_h1", "core.topological_filtration:pruned_persistence_diagram",
                    lambda fn, x: _max_persistence(fn(x))),
        Case("graph_spectral_dimension", f"{ct}:compute_spectral_dimension", lambda fn, x: fn(x), tolerance=0.35,
             note="reads high: about 1.1-1.2 for rings, 2.4-2.5 for tori up to 48x48, 3.6 for an 8x8x8 torus",
             recovery={"ring_of_64": (lattice_adjacency((64,)), 1.0),
                       "torus_16x16": (lattice_adjacency((16, 16)), 2.0)}),
        # spectra and analytic phase
        Case("spectral_slope", "sim.nuisance_scenarios.colored_noise:estimate_spectral_slope",
             lambda fn, x: fn(x, FS)[0], tolerance=0.2,
             recovery={f"chi_{c}": (power_law(c), float(c)) for c in (0, 1, 2)}),
        Case("am_bandpower_ratio", f"{probes}:spectral_bandpower_ratio", lambda fn, x: fn(x),
             nulls={"white": lambda rng: white(rng, 1), "ar1_0.9": ar1(0.9, 1)},
             effects={f"depth_{d}": am_tone(d) for d in (0.3, 0.6, 1.0)}),
        Case("band_amplitude", "validation.analytic_phase:analytic_phase_amplitude_by_band",
             lambda fn, x: float(np.median(fn(x, FS, {"alpha": (8.0, 12.0)})["alpha"][1])), tolerance=0.15,
             recovery={f"amplitude_{a}": (alpha_tone(a), float(a)) for a in (1, 2)}),
        Case("narrowband_phase_estimate",
             "tools.phase_uncertainty.candidate_estimator:estimate_narrowband_phase_uncertainty",
             _phase_error, tolerance=0.2, note="score is mean absolute phase error in radians",
             recovery={f"noise_{n}": (tone_with_truth(n), 0.0) for n in (0.02, 0.05, 0.1)}),
        Case("entropy_production_rate", "dual_engine.action_auditor:entropy_production_rate",
             lambda fn, x: abs(fn(x)), nulls={"reversible_walk": rotating_walk(0.0)},
             effects={f"rotation_{w}": rotating_walk(w) for w in (0.02, 0.05, 0.15)}),
        # winding and topological charge
        _grid_case("plaquette_Q_slice", "core.topology:compute_Q_slice", lambda fn, x: abs(fn(x)), _VORTICES),
        _grid_case("plaquette_Qabs_slice", "core.topology:compute_Qabs_slice", lambda fn, x: fn(x), _DIPOLES,
                   rule=None),
        Case("plaquette_Qz", "core.topology:compute_Qz", lambda fn, x: float(np.mean(np.abs(fn(x)[0]))), rule=0.5,
             nulls={"smooth_noisy": _field(smooth_phase(0.3)), "complex_noise": complex_noise_field},
             effects={f"vortex_noise_{s}": _field(vortex(s)) for s in (1.2, 0.8, 0.3)}),
        Case("f_dress", "core.topology:compute_f_dress", _f_dress, rule=0.1,
             note="fires if excess winding exceeds 10% of net winding (a rule chosen here)",
             nulls={"single_vortex": _field(vortex(0.1)), "smooth_no_vortex": _field(smooth_phase(0.1))},
             effects={"vortex_plus_dipoles": _vortex_with_dipoles}),
        Case("nematic_defect_charge", "core.topology:compute_nematic_defect_charge", lambda fn, x: fn(x),
             tolerance=0.1, note="truth is the director's counter-clockwise winding",
             recovery={f"charge_{k:+}": (lambda rng, k=k: (k * _angle_about(7.5, 7.5) + 0.1 * rng.standard_normal(
                 (GRID, GRID)) + np.pi / 2) % np.pi - np.pi / 2, float(k)) for k in (0.5, -0.5)}),
        Case("detect_defects", "core.defects:detect_defects", lambda fn, x: len(fn(x)), rule=0.5,
             nulls={"smooth_unit_amplitude": _field(smooth_phase(0.3)), "complex_noise": complex_noise_field},
             effects={f"cored_vortex_noise_{s}": cored_vortex_field(s) for s in (0.8, 0.4, 0.1)}),
        _grid_case("phase_grid_topology_Q", "validation.analytic_phase:phase_grid_topology_metrics",
                   lambda fn, x: abs(fn(x)["Q"]), _VORTICES),
        Case("sensor_phase_topology_Q", "validation.montage_topology:sensor_phase_topology_metrics",
             _sensor_charge, rule=0.5,
             nulls={"smooth_noisy": sensor_phases("smooth", 0.3), "uniform_random": sensor_phases("uniform", 0)},
             effects={f"vortex_noise_{s}": sensor_phases("vortex", s) for s in (1.2, 0.8, 0.3)}),
        _loop_case("triangle_winding_montage", "validation.montage_topology:triangle_winding",
                   lambda fn, x: fn(*x)),
        _loop_case("triangle_winding_reconstruction", "tools.neurotech_benchmark.reconstruction_topology:triangle_winding",
                   lambda fn, x: int(fn(x[:, None], np.array([[0, 1, 2]]))[0, 0])),
        _loop_case("triangle_loop_winding_cochain",
                   "experimental.phase_cochain_reference.cochain:compute_triangle_loop_winding",
                   lambda fn, x: fn(x, (0, 1, 2))),
        _loop_case("phase_winding_complex", "neurotopology_sim.experimental.topology.winding:phase_winding",
                   lambda fn, x: int(fn(x, _D0, _D1).face_charge[0])),
        _loop_case("csd_phase_loop_winding", "tools.surrogate_nulls.csd:phase_loop_winding",
                   lambda fn, x: fn([[complex(np.cos(p), np.sin(p))] for p in x], 0), sign=-1,
                   note="sums phase[c] - phase[c+1], so an advancing loop returns -1"),
        # perturbation and behaviour
        Case("pcist", "validation.pci_validation:pcist", lambda fn, x: fn(x, TIMES_MS),
             note="continuous index with no decision rule of its own; it is well above zero on pure noise",
             nulls={"noise_only": evoked(0.0), "ongoing_rhythm": evoked(0.0, ongoing=3.0)},
             effects={f"evoked_{s}": evoked(s) for s in (0.5, 1.0, 3.0)}),
        Case("pcist_proxy", "validation.pci_validation:pcist_proxy", lambda fn, x: fn(x),
             nulls={"noise_only": evoked(0.0), "ongoing_rhythm": evoked(0.0, ongoing=3.0)},
             effects={f"evoked_{s}": evoked(s) for s in (0.5, 1.0, 3.0)},
             note="a temporal surrogate, not PCIst; adding this evoked response lowers it"),
        Case("signal_detection_d_prime", "tools.behavioral_measurement.measurement:signal_detection",
             lambda fn, x: fn(x).d_prime,
             nulls={"guessing": yes_no_trials(0.0), "guessing_biased": yes_no_trials(0.0, bias=0.8)},
             effects={f"d_prime_{d}": yes_no_trials(d) for d in (0.5, 1.0, 2.0)}),
        # inference applied to measurements
        _p_case("permutation_test", "analysis.permutation:permutation_test",
                lambda fn, x: -fn(x[0], x[1], n_permutations=199).p_value),
        _p_case("wilcoxon_paired_test", "analysis.non_parametric:wilcoxon_paired_test",
                lambda fn, x: -fn(x[0], x[1])["p_value"]),
        Case("surrogate_test_of_plv", "validation.surrogate_testing:surrogate_test_topology_metric",
             lambda fn, x: -fn(x, lambda d: _offdiag(_plv(d)), n_surrogates=39, random_state=0)["p_value"],
             rule=-0.05,
             nulls={"white": white, "ar1_0.95": ar1(0.95), "independent_rhythms": independent_rhythms},
             effects={f"snr_{s}": lagged(s) for s in (0.25, 0.5, 1.0)},
             confounds={"common_source": zero_lag(1.0)}),
    ]
    return cases


NOT_COVERED = {
    "core.topology:compute_cubical_persistence": "needs gudhi, which is not installed here",
    "core.topology:betti_curve / persistence_landscape": "transforms of a diagram, not detectors",
    "core.topological_filtration:fast_betti_landscape": "a transform of a diagram, not a detector",
    "dual_engine.fmri_tda_pipeline:connectivity_matrix": "needs nilearn, which is not installed here",
    "tools.neurotech_benchmark.avalanche_control": "needs an optional backend that is not installed here",
    "tools.heartbeat_report_alignment:measure_synthetic_hep": "needs a full recording and report contract",
    "validation.analytic_phase:temporal_phase_proxy_metrics / channel_phase_gradient_metrics":
        "labelled proxies with no defined effect to plant",
    "validation.analytic_phase:leida_state_metrics": "clustering summary with no detection rule",
    "validation.montage_topology:signed_defect_map / net_charge_by_region": "aggregations of triangle winding",
    "dual_engine.topology_engine:compute_beta1 / compute_spectral_dimension": "field-derived graph variants; "
        "no known-answer field was constructed",
    "dual_engine.*:plv_matrix": "copies of PLV in modules that need mne, which is not installed here",
    "dual_engine.*:connectivity_metrics": "graph summaries of a PLV matrix, no planted effect defined",
    "transitions.metrics": "descriptive differences between given states",
    "field_theory, physics": "simulate or analyse model fields, not measured signals",
    "analysis.stats:bootstrap_ci": "interval estimator, not a detector",
}
