"""Synthetic exploratory Helmert coordinates and conservative OU fit checks.

The principal-log policy is sufficient for the implemented reconstruction, not
a complete test for the existence of any real logarithm or OU embedding.
"""
from __future__ import annotations

import math
import numpy as np


def build_helmert_macro_unresolved_basis(n_parcels):
    if isinstance(n_parcels, (bool, np.bool_)) or not isinstance(n_parcels, (int, np.integer)) or n_parcels < 2:
        raise ValueError("n_parcels must be an integer >= 2")
    q = np.zeros((n_parcels, n_parcels))
    q[0, :] = 1 / math.sqrt(n_parcels)
    for k in range(1, n_parcels):
        norm = math.sqrt(k * (k + 1))
        q[k, :k] = 1 / norm
        q[k, k] = -k / norm
    return q, q[1:, :]


def project_parcels_to_helmert_state(parcel_series, laplacian, *, tol=1e-10):
    x = np.asarray(parcel_series, dtype=float)
    L = np.asarray(laplacian, dtype=float)
    if x.ndim != 2 or x.shape[0] < 2 or x.shape[1] < 2 or not np.isfinite(x).all():
        raise ValueError("parcel_series must be a finite parcels-by-time matrix")
    n = x.shape[0]
    if L.shape != (n, n) or not np.isfinite(L).all() or not np.allclose(L, L.T, rtol=tol, atol=tol):
        raise ValueError("laplacian must be finite, symmetric, and match parcels")
    if not math.isfinite(tol) or tol <= 0:
        raise ValueError("tol must be finite and positive")
    scale = max(1.0, float(np.linalg.norm(L, 2)))
    if np.linalg.norm(L @ np.ones(n)) > tol * scale * math.sqrt(n):
        raise ValueError("laplacian must annihilate the constant vector")
    q, h = build_helmert_macro_unresolved_basis(n)
    reduced = h @ L @ h.T
    eig = np.linalg.eigvalsh((reduced + reduced.T) / 2)
    if eig[0] <= tol * scale:
        raise ValueError("laplacian must be connected and positive on the contrast subspace")
    return q @ x, (reduced + reduced.T) / 2


def _exp_taylor(a):
    """Independent scaling/squaring reconstruction check for small matrices."""
    norm = float(np.linalg.norm(a, np.inf))
    steps = max(0, math.ceil(math.log2(max(1.0, norm))) + 1)
    if steps > 60:
        raise ValueError("matrix magnitude is unsuitable for reconstruction")
    scaled = a / (2 ** steps)
    result = np.eye(a.shape[0])
    term = result.copy()
    for k in range(1, 81):
        term = term @ scaled / k
        result += term
        if np.linalg.norm(term, np.inf) <= 1e-15 * max(1.0, np.linalg.norm(result, np.inf)):
            break
    else:
        raise ValueError("matrix exponential failed to converge")
    for _ in range(steps):
        result = result @ result
    return result


def fit_fail_closed_continuous_ou(X, dt, *, cond_max=1e8, min_decay=1e-6,
                                  ck_tol=0.25, log_tol=1e-8, diff_tol=1e-10):
    """Fit a restricted principal-branch candidate; passing is not OU validation.

    Two-step covariance consistency is a necessary diagnostic of the chosen
    model within sampling error, not a sufficient test of Markovianity.
    No diffusion eigenvalues are clipped and no branch aliasing is excluded.
    """
    def reject(status, **details):
        return {"status": status, "valid": False, "J": None, "D": None, **details}

    raw = np.asarray(X)
    if np.iscomplexobj(raw):
        raise ValueError("X must be real")
    x = np.asarray(raw, dtype=float)
    for name, v in (("dt", dt), ("cond_max", cond_max), ("min_decay", min_decay),
                    ("ck_tol", ck_tol), ("log_tol", log_tol), ("diff_tol", diff_tol)):
        if not math.isfinite(v) or v <= 0:
            raise ValueError(f"{name} must be finite and positive")
    if cond_max <= 1:
        raise ValueError("cond_max must exceed one")
    if x.ndim != 2 or x.shape[0] < 1 or x.shape[1] < x.shape[0] + 10 or not np.isfinite(x).all():
        raise ValueError("X must be finite channels-by-samples with sufficient samples")
    n, nt = x.shape
    x = x - x.mean(axis=1, keepdims=True)
    x0, x1, x2 = x[:, :-2], x[:, 1:-1], x[:, 2:]
    c0 = x0 @ x0.T / (nt - 2)
    ev0 = np.linalg.eigvalsh(c0)
    if ev0[0] <= 0 or ev0[-1] / ev0[0] > cond_max:
        return reject("SINGULAR_OR_ILL_CONDITIONED_COVARIANCE")
    phi1 = np.linalg.solve(c0, (x1 @ x0.T / (nt - 2)).T).T
    phi2 = np.linalg.solve(c0, (x2 @ x0.T / (nt - 2)).T).T
    eig, V = np.linalg.eig(phi1)
    cond = float(np.linalg.cond(V))
    if not math.isfinite(cond) or cond > cond_max:
        return reject("PRINCIPAL_LOG_EIGENVECTORS_ILL_CONDITIONED", eigenvector_condition=cond if math.isfinite(cond) else None)
    # Conservative numerical exclusion of the principal branch cut.
    if any(z.real <= 0 and abs(z.imag) <= log_tol * max(1.0, abs(z)) for z in eig):
        return reject("PRINCIPAL_LOG_BRANCH_CUT_OR_ZERO")
    jc = (V @ np.diag(np.log(eig.astype(complex)) / dt)) @ np.linalg.inv(V)
    if np.linalg.norm(jc.imag) > log_tol * max(1.0, float(np.linalg.norm(jc.real))):
        return reject("PRINCIPAL_LOG_NOT_NUMERICALLY_REAL")
    J = jc.real
    try:
        recon = _exp_taylor(J * dt)
    except ValueError:
        return reject("EXPONENTIAL_RECONSTRUCTION_FAILED")
    err = float(np.linalg.norm(recon - phi1, "fro") / max(np.linalg.norm(phi1, "fro"), np.finfo(float).tiny))
    if not math.isfinite(err) or err > log_tol:
        return reject("EXPONENTIAL_RECONSTRUCTION_FAILED", reconstruction_error=err)
    max_real = float(np.max(np.linalg.eigvals(J).real))
    if max_real >= -min_decay:
        return reject("NON_HURWITZ_GENERATOR", max_real_eigenvalue=max_real)
    D = -(J @ c0 + c0 @ J.T) / 2
    D = (D + D.T) / 2
    min_d = float(np.linalg.eigvalsh(D)[0])
    scale = max(float(np.linalg.norm(D, 2)), np.finfo(float).tiny)
    if min_d < -diff_tol * scale:
        return reject("INVALID_NON_PSD_IMPLIED_DIFFUSION", min_diffusion_eigenvalue=min_d)
    # Tiny negative values are not silently clipped or declared PSD.
    if min_d < 0:
        return reject("DIFFUSION_NUMERICALLY_INDETERMINATE", min_diffusion_eigenvalue=min_d)
    den = float(np.linalg.norm(phi1 @ phi1, "fro"))
    if den <= np.finfo(float).tiny:
        return reject("SEMIGROUP_COMPARISON_UNDEFINED")
    ck = float(np.linalg.norm(phi2 - phi1 @ phi1, "fro") / den)
    if ck > ck_tol:
        return reject("TWO_STEP_COVARIANCE_CONSISTENCY_UNMET", two_step_relative_error=ck)
    return {"status": "candidate_passed_checks", "valid": True, "J": J, "D": D,
            "covariance": c0, "max_real_eigenvalue": max_real,
            "min_diffusion_eigenvalue": min_d, "two_step_relative_error": ck,
            "log_reconstruction_relative_error": err, "eigenvector_condition": cond,
            "limitations": ["principal_branch_only", "frequency_aliasing_not_excluded",
                            "two_step_consistency_does_not_prove_markovianity",
                            "thresholds_not_statistically_calibrated", "synthetic_exploration_only"]}
