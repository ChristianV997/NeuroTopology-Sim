"""Synthetic-only physiological regression and surrogate audit for one window.

This uses the repository's *synthetic-only* MV-IAAFT audit implementation. It
does not open BIDS files, infer subject labels, or promote scientific claims.
"""
from __future__ import annotations

import math

import numpy as np

from sciencer_d.diagnostics.observability_ports import (
    present_state_predictive_dependence, sheaf_accessibility, spectral_diagnostics,
)
from sciencer_d.diagnostics.helmert_ou_embedder import (
    fit_fail_closed_continuous_ou, project_parcels_to_helmert_state,
)
from tools.surrogate_audit.mv_iaaft import generate_mv_iaaft


def regress_declared_physiology(neural, physiology):
    """OLS with intercept and explicit, synchronized auxiliary regressors.

    Array rows are channels. No global EEG proxy is substituted for missing
    ECG/respiration. No filtering, resampling, or temporal alignment is inferred.
    """
    x = np.asarray(neural, dtype=float)
    p = np.asarray(physiology, dtype=float)
    if x.ndim != 2 or p.ndim != 2 or not x.size or not p.size or x.shape[1] != p.shape[1]:
        raise ValueError("neural and physiology must be nonempty, aligned channel-by-time arrays")
    if not np.isfinite(x).all() or not np.isfinite(p).all():
        raise ValueError("neural and physiology must be finite")
    design = np.column_stack((np.ones(x.shape[1]), p.T))
    if x.shape[1] <= design.shape[1] or np.linalg.matrix_rank(design) != design.shape[1]:
        raise ValueError("physiology regressors must be full rank with sufficient samples")
    coef, _, rank, _ = np.linalg.lstsq(design, x.T, rcond=None)
    residual = (x.T - design @ coef).T
    return residual, {"method": "ols_with_intercept", "regressor_count": int(p.shape[0]),
                      "design_rank": int(rank), "sample_count": int(x.shape[1]),
                      "alignment": "caller_supplied_not_independently_verified"}


def run_synthetic_window(neural, physiology, *, data_origin, dt, macro_indices, lag_steps=1,
                         n_surrogates=19, seed=42, max_iter=50, spectral_gate=1e-3,
                         alpha=0.05, sheaf_inputs=None, spectral_inputs=None,
                         parcel_laplacian=None, fit_ou=False, ou_options=None):
    """One prespecified CMI statistic with audited post-rank MV-IAAFT nulls.

    Quality failure or an invalid surrogate makes the p-value unavailable.
    The rank p-value is exploratory; exchangeability, physiology alignment,
    and appropriateness of the null are not established by this function.
    """
    if data_origin != "synthetic":
        raise ValueError("only caller-declared synthetic data are supported")
    if isinstance(n_surrogates, bool) or not isinstance(n_surrogates, int) or not 19 <= n_surrogates <= 500:
        raise ValueError("n_surrogates must be an integer between 19 and 500")
    if isinstance(seed, bool) or not isinstance(seed, int) or seed < 0:
        raise ValueError("seed must be a nonnegative integer")
    if not math.isfinite(alpha) or not 0 < alpha < 1:
        raise ValueError("alpha must be finite and between zero and one")
    if 1 / (n_surrogates + 1) > alpha:
        raise ValueError("too few surrogates to resolve the requested alpha")
    x = np.asarray(neural, dtype=float)
    clean, regression = regress_declared_physiology(x, physiology)
    if not isinstance(fit_ou, bool):
        raise ValueError("fit_ou must be boolean")
    if parcel_laplacian is not None:
        if list(macro_indices) != [0]:
            raise ValueError("Helmert coordinates require macro_indices=[0]")
        clean, reduced = project_parcels_to_helmert_state(clean, parcel_laplacian)
        coordinates = {"method": "orthogonal_helmert", "macro_normalization": "sum_divided_by_sqrt_K",
                       "contrast_laplacian": reduced.tolist()}
    else:
        coordinates = {"method": "caller_supplied_state"}
    observed = present_state_predictive_dependence(clean, dt, macro_indices, (lag_steps,))
    statistic = observed["lags"][0]["gaussian_plugin_cmi_nats"]
    seeds = np.random.SeedSequence(seed).spawn(n_surrogates)
    null_values, quality, failures = [], [], []
    for i, child in enumerate(seeds):
        child_seed = int(child.generate_state(1, dtype=np.uint32)[0])
        try:
            surrogate, meta = generate_mv_iaaft(x, seed=child_seed, max_iter=max_iter,
                                                spectral_gate=spectral_gate)
            quality.append({"index": i, "seed": child_seed,
                            "spectral_gate_status": meta["spectral_gate_status"],
                            "post_rank_cross_spectral_error": meta["post_rank_cross_spectral_error"],
                            "marginal_sorted_error": meta["marginal_sorted_error"]})
            if meta["spectral_gate_status"] != "MET":
                failures.append({"index": i, "reason": "surrogate_quality_unmet"})
                continue
            clean_null, _ = regress_declared_physiology(surrogate, physiology)
            if parcel_laplacian is not None:
                clean_null, _ = project_parcels_to_helmert_state(clean_null, parcel_laplacian)
            item = present_state_predictive_dependence(clean_null, dt, macro_indices, (lag_steps,))
            null_values.append(item["lags"][0]["gaussian_plugin_cmi_nats"])
        except (ValueError, np.linalg.LinAlgError) as exc:
            failures.append({"index": i, "reason": type(exc).__name__, "detail": str(exc)})
    complete = not failures and len(null_values) == n_surrogates
    p_value = (1 + sum(v >= statistic for v in null_values)) / (n_surrogates + 1) if complete else None
    rejected = complete and p_value <= alpha
    # These matrices are caller-supplied; they are NOT fitted from this window.
    # Optional downstream diagnostics are not evaluated before null rejection.
    downstream = {"status": "available_after_exploratory_null_rejection" if rejected else "not_run_gate_not_passed",
                  "input_provenance": "caller_supplied_not_estimated_from_window",
                  "sheaf": sheaf_accessibility(**sheaf_inputs) if rejected and sheaf_inputs is not None else None,
                  "spectral": spectral_diagnostics(**spectral_inputs) if rejected and spectral_inputs is not None else None}
    if rejected and fit_ou:
        candidate = fit_fail_closed_continuous_ou(clean, dt, **(ou_options or {}))
        downstream["ou_candidate"] = {k: v.tolist() if isinstance(v, np.ndarray) else v for k, v in candidate.items()}
    else:
        downstream["ou_candidate"] = None
    status = "synthetic_exploratory_rejection" if rejected else ("surrogate_not_rejected" if complete else "surrogate_audit_unmet")
    return {"status": status,
            "data_status": "caller_declared_synthetic_not_independently_verified", "scientific_validated": False,
            "regression": regression, "coordinates": coordinates, "observed": observed, "downstream": downstream,
            "null": {"method": "repository_synthetic_mv_iaaft_post_rank", "seed": seed,
                     "requested": n_surrogates, "valid": len(null_values),
                     "quality": quality, "failures": failures,
                     "upper_tail_rank_p": p_value, "alpha": alpha,
                     "exploratory_reject": None if p_value is None else p_value <= alpha,
                     "null_assumption": "per_channel_rank_IAAFT_independent_phase_evolution",
                     "limitations": ["exchangeability_unverified", "cross_spectrum_not_guaranteed",
                                     "same_fixed_auxiliary_regressors_for_surrogates",
                                     "not_a_validated_physiological_control"]}}
