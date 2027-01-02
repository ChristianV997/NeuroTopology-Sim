"""A stricter option beside ``topology_increment``: do not credit plain signal strength.

``topology_increment`` compares topology with one baseline (band power at every
channel and every pairwise correlation) and accepts a gain of any size. On
made-up recordings where only the strength of a rhythm differs, it can report
that topology adds something. This module leaves it unchanged and asks for more:

* topology must also add to a small baseline: average band power and average
  phase locking between channel pairs, per band (no sensor positions needed);
* against each baseline the diagnostic gain in log loss must be at least
  ``min_gain``. ``topology_increment.evaluate`` now always abstains
  (overlapping LOSO folds), so this module also abstains and reports only
  whether the diagnostic gain criterion was met against both baselines.

``min_gain`` and the phase-locking numbers were chosen after looking at made-up
cases. They are not calibrated for recordings, and no result here is evidence
about awareness. Nothing is downloaded.

    python -m tools.neurotech_benchmark.strength_guarded_increment --seeds 20
"""
from __future__ import annotations

import argparse
import json

import numpy as np

from .topology_increment import (ABSTAIN, ADDS, BANDS_HZ, NO_GAIN, evaluate, ordinary_features,
                                 topology_features)

SCHEMA_VERSION = "NTS.StrengthGuardedIncrement.v1"
MIN_GAIN = 0.02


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
    """``evaluate`` against both baselines; ADDS only if topology adds to each."""
    if not np.isfinite(min_gain) or min_gain < 0:
        raise ValueError("min_gain must be a finite number of zero or more")
    comparisons = {
        name: evaluate(baseline, body, topology, labels, participants, alpha=alpha, seed=seed)
        for name, baseline in (("ordinary", ordinary), ("compact", compact))
    }
    criterion = all(r["gain"] >= min_gain for r in comparisons.values())
    return {
        "schema_version": SCHEMA_VERSION,
        "evidence_class": "DIAGNOSTIC_FLOAT_ONLY",
        "verdict": ABSTAIN,
        "diagnostic_gain_criterion_met": bool(criterion),
        "min_gain": float(min_gain),
        "smallest_gain": float(min(r["gain"] for r in comparisons.values())),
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
    report = {
        scenario: sum(run(planted_data(scenario, seed=seed), seed=seed)["diagnostic_gain_criterion_met"]
                      for seed in range(args.seeds))
        for scenario in SCENARIOS
    }
    print(json.dumps({"schema_version": SCHEMA_VERSION, "synthetic": True, "seeds": args.seeds,
                      "reported_criterion_met": report, "scientific_pass": False}, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
