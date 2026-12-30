"""Neuronal-avalanche statistics against surrogate controls, using edgeofpy.

This is engineering telemetry. A branching ratio near 1, a small deviation from
criticality coefficient (DCC) or a difference from a surrogate does not show that
a system is critical, and says nothing about experience or state.

Two surrogates of the same recording are compared with the data, both at the
data's own event threshold:

- ``shared_phase`` keeps every channel's spectrum and all linear correlations
  between channels, so a difference points beyond second-order statistics;
- ``independent_phase`` keeps only each channel's spectrum, so a difference can
  also come from plain linear coupling between channels.
"""
from __future__ import annotations

import argparse
import contextlib
import io
import json
import math
import warnings
from importlib import import_module, metadata
from pathlib import Path

import numpy as np

NULLS = {"shared_phase": True, "independent_phase": False}
STATISTICS = ("n_avalanches", "mean_size", "mean_duration_s", "branching_ratio")
MIN_AVALANCHES_FOR_DCC = 100


def _backend():
    try:
        return import_module("edgeofpy")
    except ImportError as exc:
        raise RuntimeError("optional edgeofpy backend required") from exc


def _validate(data, sfreq, threshold, max_iei_s, n_surrogates, seed):
    values = np.asarray(data)
    if (values.ndim != 2 or values.shape[0] < 2 or values.dtype.kind != "f"
            or not np.isfinite(values).all()):
        raise ValueError("data must be a finite float channel x sample array with at least two channels")
    if np.any(np.ptp(values, axis=1) == 0):
        raise ValueError("constant channels are not allowed")
    if not _positive(sfreq):
        raise ValueError("sfreq must be a positive number")
    if threshold != "gaussian" and not _positive(threshold):
        raise ValueError("threshold must be 'gaussian' or a positive number of standard deviations")
    if not _positive(max_iei_s) or round(max_iei_s * sfreq) < 1:
        raise ValueError("max_iei_s must cover at least one sample")
    if type(n_surrogates) is not int or not 1 <= n_surrogates <= 1000:
        raise ValueError("n_surrogates must be an integer from 1 to 1000")
    if type(seed) is not int or not 0 <= seed < 2**32:
        raise ValueError("seed must be a 32-bit non-negative integer")
    return values.astype(float)


def _positive(value):
    return (isinstance(value, (int, float)) and not isinstance(value, bool)
            and math.isfinite(value) and value > 0)


def _number(value):
    """A finite float, or None where the statistic is undefined."""
    if value is None or np.ma.is_masked(value):
        return None
    value = float(value)
    return value if math.isfinite(value) else None


def _describe(eop, data, sfreq, threshold, bin_samples):
    bin_s = bin_samples / sfreq
    avalanches, _, events, _ = eop.detect_avalanches(data, sfreq, threshold=threshold, max_iei=bin_s)
    sizes = np.array([a["size"] for a in avalanches], dtype=int)
    bins = np.array([a["dur_bin"] for a in avalanches], dtype=int)
    ratio = None
    if len(events) >= 2 * bin_samples:
        ratio = _number(eop.branching_ratio(np.asarray(events), time_bin_size=bin_s, s_freq=sfreq))
    summary = {
        "n_avalanches": len(avalanches),
        "mean_size": _number(sizes.mean()) if len(avalanches) else None,
        "mean_duration_s": _number(np.mean([a["dur_sec"] for a in avalanches])) if len(avalanches) else None,
        "branching_ratio": ratio,
    }
    return summary, sizes, bins


def _exponents(eop, sizes, durations):
    if len(sizes) < MIN_AVALANCHES_FOR_DCC:
        return {"status": "too_few_avalanches", "required": MIN_AVALANCHES_FOR_DCC}
    # powerlaw prints progress to stdout, which would corrupt the CLI's JSON.
    with warnings.catch_warnings(record=True) as caught, contextlib.redirect_stdout(io.StringIO()):
        warnings.simplefilter("always")
        try:
            fit = eop.estimate_dcc(sizes, durations)
        except (ValueError, ZeroDivisionError, FloatingPointError, IndexError) as exc:
            return {"status": "fit_failed", "error": type(exc).__name__}
    result = {key: _number(fit[key]) for key in ("dcc", "tau", "alpha", "third",
                                                  "size_decades", "dur_decades")}
    result["status"] = "fitted"
    # edgeofpy warns when a fit cannot support a power law; keep those with the numbers.
    result["warnings"] = sorted({str(w.message) for w in caught if issubclass(w.category, UserWarning)})
    return result


def _compare(observed, samples):
    finite = [s for s in samples if s is not None]
    if observed is None or not finite:
        return {"null_mean": None, "null_std": None, "n_null": len(finite), "p_two_sided": None}
    null = np.asarray(finite, dtype=float)
    high = (1 + np.sum(null >= observed)) / (len(null) + 1)
    low = (1 + np.sum(null <= observed)) / (len(null) + 1)
    return {"null_mean": float(null.mean()), "null_std": float(null.std()), "n_null": len(finite),
            "p_two_sided": float(min(1.0, 2 * min(high, low)))}


def avalanche_control(data, sfreq, *, threshold="gaussian", max_iei_s=0.004,
                      n_surrogates=39, seed=0):
    """Describe avalanches in ``data`` and compare them with both surrogates.

    ``p_two_sided`` is an empirical rank value that cannot go below
    ``2 / (n_surrogates + 1)`` and is not corrected for the number of statistics
    and surrogates reported.
    """
    values = _validate(data, sfreq, threshold, max_iei_s, n_surrogates, seed)
    eop = _backend()
    if threshold == "gaussian":
        # One threshold, taken from the data: surrogates are Gaussian by construction.
        threshold = float(eop.gaussian_threshold(values))
        if not math.isfinite(threshold):
            raise ValueError("no departure from a Gaussian amplitude; pass a numeric threshold")
    bin_samples = int(round(max_iei_s * sfreq))
    observed, sizes, durations = _describe(eop, values, sfreq, float(threshold), bin_samples)
    rng = np.random.default_rng(seed)
    nulls = {}
    for name, shared in NULLS.items():
        samples = [_describe(eop, eop.phase_randomize(values, shared=shared, rand_seed=rng), sfreq,
                             float(threshold), bin_samples)[0] for _ in range(n_surrogates)]
        nulls[name] = {key: _compare(observed[key], [s[key] for s in samples]) for key in STATISTICS}
    return {
        "n_channels": int(values.shape[0]), "n_samples": int(values.shape[1]), "sfreq": float(sfreq),
        "threshold_sd": float(threshold), "bin_s": bin_samples / sfreq,
        "n_surrogates": n_surrogates, "seed": seed, "edgeofpy_version": metadata.version("edgeofpy"),
        "observed": observed, "nulls": nulls, "exponents": _exponents(eop, sizes, durations),
        "claim_scope": "engineering_telemetry_only", "criticality_claim": False,
    }


def main(argv=None):
    parser = argparse.ArgumentParser(description="Avalanche statistics with surrogate controls")
    parser.add_argument("npy", type=Path, help="channel x sample float array saved with numpy.save")
    parser.add_argument("--sfreq", type=float, required=True)
    parser.add_argument("--threshold", default="gaussian", help="'gaussian' or standard deviations")
    parser.add_argument("--max-iei-s", type=float, default=0.004)
    parser.add_argument("--surrogates", type=int, default=39)
    parser.add_argument("--seed", type=int, default=0)
    args = parser.parse_args(argv)
    threshold = args.threshold if args.threshold == "gaussian" else float(args.threshold)
    result = avalanche_control(np.load(args.npy, allow_pickle=False), args.sfreq, threshold=threshold,
                               max_iei_s=args.max_iei_s, n_surrogates=args.surrogates, seed=args.seed)
    print(json.dumps(result, sort_keys=True, allow_nan=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
