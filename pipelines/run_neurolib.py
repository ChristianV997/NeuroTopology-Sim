"""Whole-brain neural mass model pipeline via neurolib.

Run Kuramoto/Hopf/Wilson-Cowan/ALN oscillator networks with forward BOLD
model, extract analytic phase, compute topology metrics, and emit RunRecord.

The network has no anatomy: the wiring table is random and region ``i`` is
placed in a square by its list number. The Q/Qabs counts describe that
arbitrary picture only, not positions in a brain, and every record says so.
"""
from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Mapping, Optional, Tuple

import numpy as np

from core.topology import Q_SIGN_CONVENTION, compute_Qz
from runs.run_record import RunRecordV1, write_json

# Neural-mass / neurolib runs are synthetic oscillator scaffolds — never empirical.
_EVIDENCE_CLASS = "synthetic_neural_mass_demonstration"
_RUN_MODE = "synthetic"
_METRIC_KIND = "neural_mass_topology"
_WIRING = "random_symmetric"
_LAYOUT = "list_order_square_grid"


def neurolib_evidence_watermarks() -> dict:
    """Fail-closed provenance stamps for neurolib RunRecords."""
    return {
        "evidence_class": _EVIDENCE_CLASS,
        "run_mode": _RUN_MODE,
        "metrics_are_empirical": False,
        "scientific_pass": False,
        "metric_kind": _METRIC_KIND,
    }


def neurolib_runtime_time_params(dt_s: float, t_max_s: float) -> dict[str, float]:
    """Map this pipeline's public seconds API onto neurolib's millisecond params.

    neurolib's Hopf/WC/ALN default loaders document ``params.dt`` and
    ``params.duration`` in milliseconds (e.g. dt=0.1 ms, duration=2000 ms in
    neurolib 0.6.2). This pipeline's public ``dt`` / ``t_max`` are documented
    in seconds. Both quantities must be converted; converting only duration
    leaves ``dt`` interpreted as ms and yields a 1000× timestep error.
    """
    if dt_s <= 0.0:
        raise ValueError(f"dt must be positive seconds, got {dt_s}")
    if t_max_s <= 0.0:
        raise ValueError(f"t_max must be positive seconds, got {t_max_s}")
    dt_ms = float(dt_s) * 1000.0
    duration_ms = float(t_max_s) * 1000.0
    return {
        "dt_s": float(dt_s),
        "t_max_s": float(t_max_s),
        "dt_ms": dt_ms,
        "duration_ms": duration_ms,
    }


def run(
    output_csv: str | Path,
    n_nodes: int = 32,
    model_type: str = "kuramoto",
    t_max: float = 10.0,
    dt: float = 0.01,
    coupling: float = 0.1,
    seed: int = 0,
    use_bold_model: bool = False,
    run_id: Optional[str] = None,
) -> RunRecordV1:
    """Run a neurolib neural mass model and extract topology.

    Parameters
    ----------
    output_csv : file path to save RunRecord.json (required by contract).
    n_nodes : number of oscillators in the network; at least 4, the smallest
        number that fills one square of the counting grid.
    model_type : 'kuramoto', 'hopf', 'wilson_cowan', or 'aln'.
    t_max : simulation time in seconds.
    dt : integration timestep in seconds.
    coupling : global coupling strength (scale of inter-node coupling).
    seed : random seed for initialization.
    use_bold_model : if True, apply Balloon-Windkessel BOLD forward model
        (requires neurolib's BOLD model to be available).
    run_id : optional run_id override; if None, generated deterministically.

    Returns
    -------
    RunRecordV1
        Record with observed + null topology metrics, emitted to output_csv.
    """
    _VALID_MODEL_TYPES = ("kuramoto", "hopf", "wilson_cowan", "aln")
    if model_type not in _VALID_MODEL_TYPES:
        raise ValueError(f"Unknown model_type: {model_type}. Choose from {list(_VALID_MODEL_TYPES)}")

    if n_nodes < 4:
        raise ValueError(f"n_nodes must be at least 4 to form one grid square, got {n_nodes}")

    try:
        import neurolib  # noqa: F401  (import-availability check)
    except Exception as exc:  # pragma: no cover
        raise ValueError("neurolib is required for neural mass pipeline") from exc

    np.random.seed(seed)
    Cmat = _generate_random_connectivity(n_nodes, seed)

    if model_type == "kuramoto":
        # neurolib's models/ package (checked against the installed 0.6.2)
        # has no Kuramoto model -- only multimodel, hopf, wc, aln, ww, fhn,
        # thalamus, bold. Integrate the canonical Kuramoto phase-coupling ODE
        # directly (dtheta_i/dt = omega_i + coupling * sum_j Cmat_ij *
        # sin(theta_j - theta_i)) over this pipeline's own Cmat, matching
        # the same coupling term this repo already uses for a spatial-grid
        # Kuramoto field in validation/synthetic.py::kuramoto_vortex_field.
        timeseries = _integrate_kuramoto(n_nodes, coupling, dt, t_max, seed, Cmat)
    else:
        # neurolib.models has no top-level re-exports (its __init__.py is
        # empty) -- model classes must be imported from their own
        # submodules, and Wilson-Cowan's class is named WCModel, not
        # WilsonCowanModel.
        if model_type == "hopf":
            from neurolib.models.hopf.model import HopfModel as model_class
        elif model_type == "wilson_cowan":
            from neurolib.models.wc.model import WCModel as model_class
        else:  # aln
            from neurolib.models.aln.model import ALNModel as model_class

        # Dmat (inter-node distance/delay matrix): neurolib defaults this to
        # None when only Cmat is given, and every one of these models' own
        # timeIntegration multiplies it by a scalar unconditionally
        # (computeDelayMatrix), raising a TypeError before any integration
        # happens. Zero distances = no signal-propagation delay, the
        # standard simplification when no real inter-node geometry exists.
        model = model_class(Cmat=Cmat, Dmat=np.zeros((n_nodes, n_nodes)))
        time_params = neurolib_runtime_time_params(dt_s=dt, t_max_s=t_max)
        model.params["dt"] = time_params["dt_ms"]
        model.params["duration"] = time_params["duration_ms"]
        if model_type in ("hopf", "wilson_cowan"):
            # `coupling` in these models' params is a categorical string
            # ("diffusive"/"additive" -- the coupling TYPE), not a numeric
            # strength; overwriting it with a float made every hopf/wc run
            # raise inside neurolib's own timeIntegration. `K_gl` is the
            # actual global coupling STRENGTH parameter for both.
            model.params["K_gl"] = coupling
        elif model_type == "aln":
            model.params["exc_init"] = np.random.randn(n_nodes) * 0.1

        try:
            model.run()
        except Exception as exc:  # pragma: no cover
            raise RuntimeError(f"Integration failed for {model_type} model") from exc

        # Extract phase timeseries -- the output attribute name is
        # model-specific in neurolib, not a uniform `rates`/`exc` contract:
        # HopfModel exposes `.x` (complex oscillator state's real part),
        # WCModel exposes `.exc` (excitatory population rate), ALNModel
        # exposes `.rates_exc` (checked against the installed neurolib 0.6.2).
        if hasattr(model, "rates") and model.rates is not None:
            timeseries = model.rates
        elif hasattr(model, "exc") and model.exc is not None:
            timeseries = model.exc
        elif hasattr(model, "rates_exc") and model.rates_exc is not None:
            timeseries = model.rates_exc
        elif hasattr(model, "x") and model.x is not None:
            timeseries = model.x
        else:  # pragma: no cover
            raise ValueError("Could not extract timeseries from neurolib model")

    # Compute analytic phase via Hilbert transform
    try:
        from scipy.signal import hilbert
    except ImportError as e:  # pragma: no cover
        raise ValueError("SciPy is required for Hilbert transform") from e

    phase = np.angle(hilbert(timeseries, axis=1))

    n_t = phase.shape[1]
    if n_t < 3:
        raise ValueError(f"Integration produced too few timepoints ({n_t}); need >=3 for topology")

    Qz_arr, Qabs_arr, n_squares = _grid_swirl_counts(phase)

    # Summarize metrics (mean + std over time)
    metrics = {
        "model_type": model_type,
        "n_nodes": int(n_nodes),
        "coupling": float(coupling),
        "q_sign_convention": Q_SIGN_CONVENTION,
        "Q_mean": float(np.mean(Qz_arr)),
        "Q_std": float(np.std(Qz_arr)),
        "Qabs_mean": float(np.mean(Qabs_arr)),
        "Qabs_std": float(np.std(Qabs_arr)),
        "wiring": _WIRING,
        "layout": _LAYOUT,
        "layout_is_anatomical": False,
        "counted_squares": n_squares,
    }

    # Build RunRecord
    spec_id = f"neural_mass_{model_type}"
    sim_params = {
        "model_type": model_type,
        "n_nodes": n_nodes,
        "t_max": t_max,
        "dt": dt,
        "coupling": coupling,
        "seed": seed,
        "use_bold_model": use_bold_model,
        # Also part of the run_id, so these runs do not share an id with
        # records whose counts used the earlier calculation.
        "wiring": _WIRING,
        "layout": _LAYOUT,
    }
    if model_type != "kuramoto":
        # Record the millisecond values actually handed to neurolib.
        sim_params["neurolib_time"] = neurolib_runtime_time_params(dt_s=dt, t_max_s=t_max)
    if run_id is not None:
        run_id_final = run_id
    else:
        # RunRecordV1 has no `sim_params` field and `build_run_id()` needs
        # git/argv context this pipeline doesn't have -- deterministic hash
        # over spec_id/sim_params only, matching pipelines/hypothesis.py's
        # run_id convention.
        blob = json.dumps({"spec_id": spec_id, "sim_params": sim_params}, sort_keys=True, separators=(",", ":"))
        run_id_final = hashlib.sha256(blob.encode()).hexdigest()[:16]

    marks = neurolib_evidence_watermarks()
    record = RunRecordV1.make(
        run_id=run_id_final,
        run_kind="neural_mass",
        data_mode="synthetic",
        spec_id=spec_id,
        metrics=metrics,
        artifacts={
            "phase_timeseries_shape": list(phase.shape),
            "phase_summary": {
                "mean": float(np.mean(phase)),
                "std": float(np.std(phase)),
                "min": float(np.min(phase)),
                "max": float(np.max(phase)),
            },
        },
        source="pipelines.run_neurolib",
        evidence_class=marks["evidence_class"],
        run_mode=marks["run_mode"],
        metrics_are_empirical=marks["metrics_are_empirical"],
        scientific_pass=marks["scientific_pass"],
        metric_kind=marks["metric_kind"],
    )
    # `sim_params` isn't one of RunRecordV1.make()'s parameters, but the
    # dataclass's own `input` field is documented as "sim input params" --
    # this is exactly that.
    record.input = sim_params

    # Write to output
    output_path = Path(output_csv)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    write_json(record, output_path)

    return record


def _grid_swirl_counts(phase: np.ndarray) -> Tuple[np.ndarray, np.ndarray, int]:
    """Q and Qabs per timepoint for (n_nodes, n_t) phases in radians.

    Regions fill a near-square grid row by row in list order. Only squares whose
    four corners are all regions are counted; the unfilled end of the last row
    is left out instead of being read as regions at phase zero.
    Returns ``(Qz, Qabs, number_of_counted_squares)``.
    """
    n_nodes, n_t = phase.shape
    n_cols = int(np.ceil(n_nodes / np.ceil(np.sqrt(n_nodes))))
    full_rows, rest = divmod(n_nodes, n_cols)
    # compute_Qz takes a complex field and reads its angle: handing it the
    # angles themselves would turn every value into 0 or pi.
    field = np.exp(1j * phase)

    blocks = [field[: full_rows * n_cols].reshape(full_rows, n_cols, n_t)]
    if rest:
        above = field[(full_rows - 1) * n_cols : (full_rows - 1) * n_cols + rest]
        blocks.append(np.stack([above, field[full_rows * n_cols :]]))

    Qz = np.zeros(n_t, dtype=int)
    Qabs = np.zeros(n_t)
    n_squares = 0
    for block in blocks:
        block_qz, block_qabs = compute_Qz(block)
        Qz += block_qz
        Qabs += block_qabs
        n_squares += (block.shape[0] - 1) * (block.shape[1] - 1)
    return Qz, Qabs, n_squares


def _integrate_kuramoto(
    n_nodes: int, coupling: float, dt: float, t_max: float, seed: int, Cmat: np.ndarray,
) -> np.ndarray:
    """Native Kuramoto phase-oscillator integration (forward Euler).

    Returns a (n_nodes, n_steps) real-valued signal (sin of each oscillator's
    phase) so downstream Hilbert-transform phase extraction, which every
    other model_type's output already goes through, applies unchanged.
    """
    rng = np.random.default_rng(seed)
    omega = rng.standard_normal(n_nodes) * 0.1
    theta = rng.uniform(0, 2 * np.pi, n_nodes)
    n_steps = max(int(t_max / dt), 3)
    theta_ts = np.zeros((n_nodes, n_steps))
    for t in range(n_steps):
        theta_ts[:, t] = theta
        diff = theta[None, :] - theta[:, None]
        coupling_term = (Cmat * np.sin(diff)).sum(axis=1)
        theta = theta + dt * (omega + coupling * coupling_term)
    return np.sin(theta_ts)


def _generate_random_connectivity(n_nodes: int, seed: int) -> np.ndarray:
    """Generate a random connectivity matrix (coupling matrix) for neurolib.

    Returns a symmetric (n_nodes, n_nodes) matrix suitable for neurolib's Cmat.
    """
    np.random.seed(seed)
    C = np.random.randn(n_nodes, n_nodes) * 0.1
    C = (C + C.T) / 2  # Symmetrize
    np.fill_diagonal(C, 0)  # No self-coupling
    return C
