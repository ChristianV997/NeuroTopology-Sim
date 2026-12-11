"""Exploratory Gaussian observability diagnostics for conditioned trajectories.

These functions do not perform physiological regression, surrogate gating, or
validate a fitted continuous-time generator. Callers must not treat their output
as a statistical detection or an empirical/clinical conclusion.
"""
from __future__ import annotations

import math
from typing import Sequence

import numpy as np


def _symmetric_matrix(value, name, size=None):
    x = np.asarray(value, dtype=float)
    if x.ndim != 2 or x.shape[0] != x.shape[1] or (size is not None and x.shape != (size, size)):
        raise ValueError(f"{name} must be a square matrix of the expected size")
    if not np.isfinite(x).all() or not np.allclose(x, x.T, rtol=1e-10, atol=1e-12):
        raise ValueError(f"{name} must be finite and symmetric")
    return (x + x.T) / 2


def _positive_definite(x, name):
    values = np.linalg.eigvalsh(x)
    if values[0] <= 1e-12 * max(0.0, float(values[-1])):
        raise ValueError(f"{name} must be positive definite and numerically full rank")
    try:
        np.linalg.cholesky(x)
    except np.linalg.LinAlgError as exc:
        raise ValueError(f"{name} must be positive definite") from exc


def _indices(indices, size):
    raw = list(indices)
    if not raw or any(isinstance(i, (bool, np.bool_)) or not isinstance(i, (int, np.integer)) for i in raw):
        raise ValueError("macro_indices must contain integer channel indices")
    if len(set(raw)) != len(raw) or min(raw) < 0 or max(raw) >= size or len(raw) == size:
        raise ValueError("macro_indices must be distinct, in range, and leave at least one hidden channel")
    return raw, [i for i in range(size) if i not in set(raw)]


def _conditional_covariance(cov, target, given):
    aa = cov[np.ix_(target, target)]
    ab = cov[np.ix_(target, given)]
    bb = cov[np.ix_(given, given)]
    _positive_definite(bb, "conditioning covariance")
    value = aa - ab @ np.linalg.solve(bb, ab.T)
    value = (value + value.T) / 2
    _positive_definite(value, "conditional covariance")
    return value


def present_state_predictive_dependence(X, dt: float, macro_indices: Sequence[int], lag_steps=(1, 2, 4)):
    """Plug-in Gaussian conditional MI for each lag, in nats per sample.

    Estimates I(M[t+lag]; Z[t] | M[t]) from sample covariances; no continuum
    rate, causal effect, crossover, or surrogate significance is inferred.
    """
    x = np.asarray(X, dtype=float)
    if x.ndim != 2 or not np.isfinite(x).all():
        raise ValueError("X must be a finite channels-by-samples matrix")
    if not np.isfinite(dt) or dt <= 0:
        raise ValueError("dt must be finite and positive")
    m, z = _indices(macro_indices, x.shape[0])
    lags = list(lag_steps)
    if not lags:
        raise ValueError("at least one lag is required")
    rows = []
    for lag in lags:
        if isinstance(lag, (bool, np.bool_)) or not isinstance(lag, (int, np.integer)) or lag <= 0:
            raise ValueError("lag steps must be positive integers")
        n = x.shape[1] - int(lag)
        dims = 2 * len(m) + len(z)
        if n <= dims + 1:
            raise ValueError("insufficient paired observations for covariance estimation")
        y = np.concatenate((x[m, lag:], x[m, :-lag], x[z, :-lag]), axis=0)
        cov = np.atleast_2d(np.cov(y, bias=True))
        _positive_definite(cov, "joint lag covariance (possible redundant channels)")
        n_m = len(m)
        future = list(range(n_m))
        present = list(range(n_m, 2 * n_m))
        all_present = list(range(n_m, dims))
        c0 = _conditional_covariance(cov, future, present)
        c1 = _conditional_covariance(cov, future, all_present)
        _, log0 = np.linalg.slogdet(c0)
        _, log1 = np.linalg.slogdet(c1)
        val = float((log0 - log1) / 2)
        if val < -1e-10 or not math.isfinite(val):
            raise ValueError("invalid conditional information estimate")
        rows.append({"lag_steps": int(lag), "lag_seconds": float(lag * dt),
                     "gaussian_plugin_cmi_nats": max(0.0, val), "paired_samples": n})
    return {"status": "exploratory_ungated", "estimator": "gaussian_sample_covariance_plugin",
            "conditioning": "I(M_future;Z_present|M_present)", "lags": rows,
            "limitations": ["finite_sample_bias", "not_history_conditioned_transfer_entropy",
                            "not_causal", "no_surrogate_significance", "no_preprocessing_verification"]}


def sheaf_accessibility(B, diffusion_macro, laplacian, hidden_covariance, *, cross_diffusion=None,
                         tolerance=1e-10):
    """Geometric access and conditional availability of the energy bound.

    ``hidden_covariance`` describes centered hidden fluctuations. A bound is
    reported only when noise independence and kernel support are verified.
    """
    b = np.asarray(B, dtype=float)
    if b.ndim != 2 or not b.size or not np.isfinite(b).all():
        raise ValueError("B must be a nonempty finite matrix")
    m, n = b.shape
    dm = _symmetric_matrix(diffusion_macro, "diffusion_macro", m)
    delta = _symmetric_matrix(laplacian, "laplacian", n)
    cov = _symmetric_matrix(hidden_covariance, "hidden_covariance", n)
    _positive_definite(dm, "diffusion_macro")
    if not np.isfinite(tolerance) or tolerance <= 0:
        raise ValueError("tolerance must be finite and positive")
    vals, vecs = np.linalg.eigh(delta)
    scale = max(1.0, float(np.max(np.abs(vals))))
    if vals[0] < -tolerance * scale or np.linalg.eigvalsh(cov)[0] < -tolerance * max(1.0, np.linalg.norm(cov, 2)):
        raise ValueError("laplacian and hidden covariance must be positive semidefinite")
    keep = vals > tolerance * scale
    inv = np.zeros_like(vals)
    inv[keep] = 1 / np.sqrt(vals[keep])
    delta_inv_sqrt = (vecs * inv) @ vecs.T
    dv, du = np.linalg.eigh(dm)
    dm_inv_sqrt = (du * (1 / np.sqrt(dv))) @ du.T
    access = dm_inv_sqrt @ b @ delta_inv_sqrt
    op = float(np.linalg.norm(access, 2))
    energy = float(np.trace(delta @ cov) / 2)
    kernel = vecs[:, ~keep]
    kernel_variance = float(np.trace(kernel.T @ cov @ kernel)) if kernel.size else 0.0
    if cross_diffusion is None:
        cross_status, cross_norm = "unverified", None
    else:
        cross = np.asarray(cross_diffusion, dtype=float)
        if cross.shape != (m, n) or not np.isfinite(cross).all():
            raise ValueError("cross_diffusion must be finite with shape (macro, hidden)")
        cross_norm = float(np.linalg.norm(cross))
        cross_status = "within_tolerance" if cross_norm <= tolerance else "nonzero"
    reasons = []
    if cross_status != "within_tolerance":
        reasons.append("independent_driving_noise_not_verified")
    if kernel_variance > tolerance * max(1.0, float(np.trace(cov))):
        reasons.append("hidden_covariance_has_laplacian_kernel_component")
    return {"status": "exploratory_ungated", "accessibility_operator_norm": op,
            "laplacian_kernel_dimension": int(np.count_nonzero(~keep)),
            "kernel_variance": kernel_variance, "expected_centered_sheaf_energy": energy,
            "cross_diffusion_norm": cross_norm, "cross_diffusion_status": cross_status,
            "bound_status": "assumptions_checked_not_a_significance_test" if not reasons else "unavailable",
            "bound_unavailable_reasons": reasons,
            "predictive_rate_upper_bound": None if reasons else float(op * op * energy / 2)}


def spectral_diagnostics(J, diffusion, readout, *, cluster_indices=None, condition_limit=1e8):
    """Inspect a supplied generator; does not estimate one from sampled data.

    Cluster indices refer to NumPy's returned eigenvalue order. No automatic
    regime classification, critical asymptotic claim, or mode selection occurs.
    """
    j = np.asarray(J, dtype=float)
    if j.ndim != 2 or j.shape[0] != j.shape[1] or not j.size or not np.isfinite(j).all():
        raise ValueError("J must be a nonempty finite square matrix")
    n = j.shape[0]
    d = _symmetric_matrix(diffusion, "diffusion", n)
    if np.linalg.eigvalsh(d)[0] < -1e-10 * max(1.0, float(np.linalg.norm(d, 2))):
        raise ValueError("diffusion must be positive semidefinite")
    b = np.asarray(readout, dtype=float)
    if b.ndim != 2 or b.shape[1] != n or not b.size or not np.isfinite(b).all():
        raise ValueError("readout must be a finite matrix with one column per state")
    if not math.isfinite(condition_limit) or condition_limit <= 1:
        raise ValueError("condition_limit must exceed one")
    eigenvalues, right = np.linalg.eig(j)
    maximum_real = float(np.max(eigenvalues.real))
    svals = np.linalg.svd(j, compute_uv=False)
    dc = None if svals[-1] <= 1e-12 * svals[0] else float(1 / svals[-1])
    condition = float(np.linalg.cond(right))
    result = {"status": "exploratory_ungated", "max_real_eigenvalue": maximum_real,
              "is_hurwitz": maximum_real < 0, "dc_susceptibility_norm": dc,
              "eigenvector_condition_number": condition if math.isfinite(condition) else None,
              "mode_status": "unavailable_ill_conditioned" if condition > condition_limit or not math.isfinite(condition) else "available",
              "modes": [], "cluster_projector_norm": None,
              "limitations": ["supplied_model_not_a_trajectory_fit", "no_asymptotic_variance_claim", "no_significance_test"]}
    if result["mode_status"] != "available":
        return result
    left_rows = np.linalg.inv(right)
    for k, lam in enumerate(eigenvalues):
        r, left = right[:, k], left_rows[k, :]
        projector = np.outer(r, left)
        result["modes"].append({"index": k, "eigenvalue_real": float(lam.real),
                                "eigenvalue_imag": float(lam.imag),
                                "projector_norm": float(np.linalg.norm(projector, 2)),
                                "noise_projection": float(np.real(left @ d @ left.conj())),
                                "readout_overlap_squared": float(np.linalg.norm(b @ r) ** 2)})
    if cluster_indices is not None:
        indices = list(cluster_indices)
        if not indices or any(isinstance(i, (bool, np.bool_)) or not isinstance(i, (int, np.integer)) or i < 0 or i >= n for i in indices) or len(set(indices)) != len(indices):
            raise ValueError("cluster_indices must be distinct indices into returned modes")
        projector = right[:, indices] @ left_rows[indices, :]
        result["cluster_projector_norm"] = float(np.linalg.norm(projector, 2))
        result["cluster_indices"] = [int(i) for i in indices]
        result["limitations"].append("cluster_is_caller_selected_isolation_not_verified")
    return result
