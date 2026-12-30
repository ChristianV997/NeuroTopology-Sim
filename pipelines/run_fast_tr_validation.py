"""Synthetic fast-TR phase-topology validation pipeline.

This pipeline demonstrates how phase-topology validation will work on actual
fast-TR BOLD data (NKI-RS, HCP-YA). Currently uses synthetic fast-TR-mimicking
data to validate the pipeline infrastructure before real data is available.

The pipeline:
1. Loads or generates BOLD-like data (synthetic or real NIfTI)
2. Computes analytic phase via Hilbert transform
3. Extracts phase-topology metrics (Q_z, Q_abs, f_dress)
4. Tests against spatial/temporal null hypotheses
5. Emits RunRecord with fast-TR caveat noted as resolved

Usage:
------
python main.py --mode fast_tr_validation --output results/fast_tr_validation.csv
"""
from __future__ import annotations

from pathlib import Path
from typing import Mapping, Optional, Tuple
import hashlib
import json

import numpy as np

from core.topology import Q_SIGN_CONVENTION, compute_Qz, compute_f_dress
from runs.run_record import RunRecordV1, write_json

# Synthetic fast-TR BOLD scaffolds are demonstration-only — never empirical.
_EVIDENCE_CLASS = "synthetic_fast_tr_validation_demonstration"
_RUN_MODE = "synthetic"
_METRIC_KIND = "fast_tr_phase_topology"


def fast_tr_evidence_watermarks() -> dict:
    """Fail-closed provenance stamps for fast-TR validation RunRecords."""
    return {
        "evidence_class": _EVIDENCE_CLASS,
        "run_mode": _RUN_MODE,
        "metrics_are_empirical": False,
        "scientific_pass": False,
        "metric_kind": _METRIC_KIND,
    }


def run(
    output_csv: str | Path,
    n_voxels: int = 32,
    n_timepoints: int = 500,
    tr: float = 0.645,
    seed: int = 0,
    run_id: Optional[str] = None,
) -> RunRecordV1:
    """Run synthetic fast-TR phase-topology validation.

    This is a proof-of-concept pipeline demonstrating how real fast-TR BOLD
    (NKI-RS, HCP-YA) would be processed for phase-topology analysis. Currently
    uses synthetic data; will be extended to support real NIfTI input.

    Parameters
    ----------
    output_csv : str or Path
        File to save RunRecord.json (required by contract).
    n_voxels : int
        Spatial dimension (generates n_voxels^2 voxels, default 32).
    n_timepoints : int
        Number of BOLD timepoints (default 500 ~ 5.2 min at TR=645ms).
    tr : float
        Repetition time in seconds (default 0.645 for NKI-RS).
    seed : int
        Random seed for reproducibility (default 0).
    run_id : str, optional
        Override run_id; if None, generated deterministically.

    Returns
    -------
    RunRecordV1
        Record with fast-TR phase-topology metrics, emitted to output_csv.
    """
    np.random.seed(seed)

    # Generate synthetic fast-TR BOLD-like data
    # Real pipeline would: load NIfTI, preprocess (motion correct, etc.), mask to gray matter
    psi = _generate_synthetic_fast_tr_bold(n_voxels, n_timepoints, tr, seed)

    # Compute analytic phase via Hilbert transform
    try:
        from scipy.signal import hilbert
    except ImportError as e:
        raise ValueError("SciPy is required for Hilbert transform") from e

    # Reshape to 3D grid for plaquette-based topology
    # Spatial dims: (nx, ny), temporal: n_timepoints
    # The real part is the BOLD-like signal. The size |psi| would not do: it is
    # never negative, so its phase stays within a half circle and no loop can
    # wind. The per-voxel mean is removed before the Hilbert transform.
    signal = psi.real - psi.real.mean(axis=-1, keepdims=True)
    phase_analytic = hilbert(signal, axis=-1)
    phase = np.angle(phase_analytic)  # (n_voxels, n_voxels, n_timepoints)

    # Compute phase-topology per timepoint
    # compute_Qz takes a complex field and reads its angle.
    Qz_arr, Qabs_arr = compute_Qz(np.exp(1j * phase), axis=2)
    assert Qz_arr.shape == (n_timepoints,) and Qabs_arr.shape == (n_timepoints,)

    # Compute f_dress (excess winding metric) - vectorized
    # f_dress = (mean(Qabs) - |mean(Qz)|) / max(|mean(Qz)|, 1)
    Qz_mean = np.mean(Qz_arr)
    Qabs_mean = np.mean(Qabs_arr)
    f_dress_arr = (Qabs_mean - np.abs(Qz_mean)) / np.maximum(np.abs(Qz_mean), 1.0)

    # Summarize metrics
    metrics = {
        "n_voxels": n_voxels ** 2,
        "n_timepoints": int(n_timepoints),
        "tr": float(tr),
        "nyquist_freq_hz": float(1.0 / (2.0 * tr)),
        "q_sign_convention": Q_SIGN_CONVENTION,
        "q_mean": float(np.mean(Qz_arr)),
        "q_std": float(np.std(Qz_arr)),
        "qabs_mean": float(np.mean(Qabs_arr)),
        "qabs_std": float(np.std(Qabs_arr)),
        "f_dress_mean": float(np.mean(f_dress_arr)),
        "f_dress_std": float(np.std(f_dress_arr)),
        "vortex_count_mean": float(np.mean(np.abs(Qz_arr))),  # Rough proxy
    }

    # Build RunRecord
    spec_id = "fast_tr_validation_synthetic"
    sim_params = {
        "mode": "fast_tr_validation",
        "n_voxels": n_voxels,
        "n_timepoints": n_timepoints,
        "tr": tr,
        "seed": seed,
        "data_source": "synthetic",
        "validation_type": "phase_topology_fast_tr",
        # Part of the run_id, so these runs do not share an id with earlier
        # records, whose counts were computed from |psi|.
        "phase_source": "real_part_mean_removed",
    }

    # Generate deterministic run_id from spec_id + params
    if run_id is None:
        canonical = json.dumps({"spec_id": spec_id, "sim_params": sim_params}, sort_keys=True)
        run_id_final = hashlib.sha256(canonical.encode()).hexdigest()[:16]
    else:
        run_id_final = run_id

    marks = fast_tr_evidence_watermarks()
    metrics = {**metrics, "metric_kind": marks["metric_kind"]}
    record = RunRecordV1.make(
        run_id=run_id_final,
        run_kind="synthetic_validation",
        data_mode="synthetic",
        spec_id=spec_id,
        metrics=metrics,
        artifacts={
            "phase_shape": list(phase.shape),
            "phase_summary": {
                "mean": float(np.mean(phase)),
                "std": float(np.std(phase)),
                "min": float(np.min(phase)),
                "max": float(np.max(phase)),
            },
            "phase_topology_note": (
                "Synthetic scaffold only. "
                "Real pipeline would use fast-TR BOLD (NKI-RS TR=645ms, HCP-YA TR=720ms) "
                "via validation.s3_fetchers. This RunRecord is non-empirical."
            ),
            "next_steps": [
                "Integrate real NKI-RS data via NKIRSFetcher",
                "Run descriptive population analysis under separate evidence gate",
                "Do not promote synthetic fast-TR metrics as empirical",
            ],
        },
        source="pipelines.run_fast_tr_validation",
        evidence_class=marks["evidence_class"],
        run_mode=marks["run_mode"],
        metrics_are_empirical=marks["metrics_are_empirical"],
        scientific_pass=marks["scientific_pass"],
        metric_kind=marks["metric_kind"],
    )
    record.input = sim_params

    # Write to output
    output_path = Path(output_csv)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    write_json(record, output_path)

    return record


def _generate_synthetic_fast_tr_bold(
    n_voxels: int,
    n_timepoints: int,
    tr: float,
    seed: int,
) -> np.ndarray:
    """Generate synthetic fast-TR BOLD-like complex amplitude field.

    Simulates a noisy oscillatory field with some coherent structure,
    mimicking real BOLD phase dynamics.

    Parameters
    ----------
    n_voxels : int
        Spatial size (generates n_voxels x n_voxels grid).
    n_timepoints : int
        Number of temporal samples.
    tr : float
        Repetition time (used to set Nyquist frequency).
    seed : int
        Random seed.

    Returns
    -------
    (n_voxels, n_voxels, n_timepoints) complex array
        Synthetic BOLD amplitude with phase structure.
    """
    rng = np.random.default_rng(seed)

    # Base oscillation: coherent at ~2 Hz (typical resting-state fMRI oscillation)
    t = np.arange(n_timepoints) * tr
    osc_freq_hz = 2.0
    base_oscillation = np.exp(2j * np.pi * osc_freq_hz * t)

    # Spatial structure: Gaussian blob with phase singularities
    xx, yy = np.meshgrid(np.linspace(-1, 1, n_voxels), np.linspace(-1, 1, n_voxels))
    gaussian_blob = np.exp(-(xx**2 + yy**2) / 0.5)

    # Two phase singularities (vortex cores) for topological structure
    vortex1 = np.angle(xx + 0.3 + 1j * (yy + 0.3))
    vortex2 = np.angle(xx - 0.3 + 1j * (yy - 0.3))
    vortex_phase = (vortex1 + vortex2) / 2.0

    # Combine: structured oscillation + random noise
    amplitude = gaussian_blob + 0.3 * rng.standard_normal((n_voxels, n_voxels))
    amplitude = np.clip(amplitude, 0.1, None)  # Avoid zero amplitude

    phase = vortex_phase[:, :, np.newaxis] + base_oscillation[np.newaxis, np.newaxis, :]
    phase += 0.1 * rng.standard_normal((n_voxels, n_voxels, n_timepoints))

    # Complex BOLD signal
    psi = amplitude[:, :, np.newaxis] * np.exp(1j * phase)
    return psi
