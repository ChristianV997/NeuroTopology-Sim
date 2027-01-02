"""Descriptive-only dual-baseline companion beside ``topology_increment``.

``topology_increment`` v2 compares topology with one baseline (band power at
every channel and every pairwise correlation) under leave-one-participant-out
(LOSO) cross-validation and always returns ``ABSTAIN`` with
``evidence_class="DIAGNOSTIC_FLOAT_ONLY"`` and ``p_value=None``, because
overlapping LOSO folds do not support an independent paired sign-flip test.

This module leaves ``topology_increment`` unchanged and adds a second, compact
baseline (mean log band power and mean pairwise phase locking per band, no
sensor positions required) to guard against crediting plain rhythm-strength
differences in descriptive diagnostics:

* compares the augmented model against both ``ordinary`` and ``compact``
  baselines via ``topology_increment.evaluate``;
* inherits ``ABSTAIN``, ``evidence_class="DIAGNOSTIC_FLOAT_ONLY"``, and
  ``p_value=None``; never emits ``TOPOLOGY_ADDS``;
* reports descriptive log-loss gains per baseline, the smaller of the two
  gains, whether the gain is positive against both baselines, and whether it
  meets ``min_gain`` against both baselines.

``min_gain`` and the phase-locking summaries are uncalibrated synthetic
diagnostics. No result here is evidence about awareness. Nothing is downloaded.

    python -m tools.neurotech_benchmark.strength_guarded_increment --seeds 20
"""
from __future__ import annotations

import argparse
import json

import numpy as np

from .topology_increment import (ABSTAIN, BANDS_HZ, evaluate, ordinary_features,
                                 topology_features)

SCHEMA_VERSION = "NTS.StrengthGuardedIncrement.v2"
EVIDENCE_CLASS = "DIAGNOSTIC_FLOAT_ONLY"
MIN_GAIN = 0.01


def compact_features(X, sfreq: float) -> np.ndarray:
    """Per band: mean log power over channels and mean phase locking over channel pairs."""
    X = np.asarray(X, dtype=np.float64)
    n_bands, channels = len(BANDS_HZ), X.shape[1]
    power = ordinary_features(X, sfreq)[:, :n_bands * channels]
    power = power.reshape(len(X), n_bands, channels).mean(axis=2)

    samples = X.shape[-1]
    freqs = np.fft.fftfreq(samples, 1 / sfreq)
    spectrum = np.fft.fft(X - X.mean(axis=-1, keepdims=True), axis=-1)
    upper = np.triu_indices(channels, 1)
    edge = samples // 10  # the filtered ends are unreliable
    locking = np.empty((len(X), n_bands))
    for column, (lo, hi) in enumerate(BANDS_HZ):
        analytic = np.fft.ifft(spectrum * (2.0 * ((freqs >= lo) & (freqs < hi))), axis=-1)
        unit = np.exp(1j * np.angle(analytic[..., edge:samples - edge]))
        agreement = np.abs(unit @ unit.conj().swapaxes(1, 2)) / unit.shape[-1]
        locking[:, column] = agreement[:, upper[0], upper[1]].mean(axis=1)
    return np.column_stack([power, locking])


def guarded_evaluate(ordinary, compact, body, topology, labels, participants, *,
                     alpha: float = 0.05, seed: int = 0, min_gain: float = MIN_GAIN) -> dict:
    """Run descriptive LOSO ``evaluate`` against both baselines; always ``ABSTAIN``."""
    if isinstance(min_gain, bool) or not np.isfinite(min_gain) or min_gain < 0:
        raise ValueError("min_gain must be a finite number of zero or more")
    comparisons = {
        name: evaluate(baseline, body, topology, labels, participants, alpha=alpha, seed=seed)
        for name, baseline in (("ordinary", ordinary), ("compact", compact))
    }
    descriptive_gains = {name: float(result["gain"]) for name, result in comparisons.items()}
    smallest_gain = float(min(descriptive_gains.values()))
    return {
        "schema_version": SCHEMA_VERSION,
        "evidence_class": EVIDENCE_CLASS,
        "verdict": ABSTAIN,
        "inference_status": "overlapping_loso_folds",
        "topology_information_status": "not_established_by_array_comparison",
        "p_value": None,
        "min_gain": float(min_gain),
        "descriptive_gains": descriptive_gains,
        "smallest_gain": smallest_gain,
        "positive_against_both": bool(all(gain > 0.0 for gain in descriptive_gains.values())),
        "meets_min_gain_against_both": bool(all(gain >= min_gain for gain in descriptive_gains.values())),
        "comparisons": comparisons,
        "scientific_pass": False,
    }


def run(data: dict, *, alpha: float = 0.05, seed: int = 0, min_gain: float = MIN_GAIN) -> dict:
    """Extract all feature sets from ``data`` (as ``planted_data`` returns it) and compare."""
    epochs, sfreq = data["epochs"], float(data["sfreq"])
    return guarded_evaluate(ordinary_features(epochs, sfreq), compact_features(epochs, sfreq),
                            data["body"], topology_features(epochs), data["labels"],
                            data["participants"], alpha=alpha, seed=seed, min_gain=min_gain)


def main(argv: list[str] | None = None) -> int:
    from .topology_increment import SCENARIOS, planted_data

    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--seeds", type=int, default=20)
    args = parser.parse_args(argv)
    if args.seeds < 1:
        parser.error("at least one seed required")
    positive_both = {}
    meets_min_both = {}
    for scenario in SCENARIOS:
        results = [run(planted_data(scenario, seed=seed), seed=seed) for seed in range(args.seeds)]
        positive_both[scenario] = sum(bool(r["positive_against_both"]) for r in results)
        meets_min_both[scenario] = sum(bool(r["meets_min_gain_against_both"]) for r in results)
    print(json.dumps({
        "schema_version": SCHEMA_VERSION,
        "evidence_class": EVIDENCE_CLASS,
        "verdict": ABSTAIN,
        "synthetic": True,
        "seeds": args.seeds,
        "positive_against_both": positive_both,
        "meets_min_gain_against_both": meets_min_both,
        "scientific_pass": False,
    }, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
