"""Deterministic synthetic smoke run; no real data or output files are used."""
from __future__ import annotations

import argparse
import json

import numpy as np

from sciencer_d.diagnostics.conditioned_pipeline import run_synthetic_window


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--seed", type=int, default=2026)
    parser.add_argument("--n-surrogates", type=int, default=19)
    parser.add_argument("--samples", type=int, default=512)
    parser.add_argument("--max-iter", type=int, default=10)
    args = parser.parse_args()
    if args.samples < 64:
        parser.error("--samples must be at least 64")
    rng = np.random.default_rng(args.seed)
    auxiliary = rng.normal(size=(1, args.samples))
    hidden = rng.normal(size=args.samples)
    macro = np.r_[0.0, hidden[:-1]] + rng.normal(scale=0.4, size=args.samples)
    neural = np.vstack((macro, hidden)) + 0.5 * auxiliary
    result = run_synthetic_window(neural, auxiliary, data_origin="synthetic", dt=0.01,
                                  macro_indices=[0], n_surrogates=args.n_surrogates,
                                  seed=args.seed, max_iter=args.max_iter)
    print(json.dumps(result, indent=2, allow_nan=False))


if __name__ == "__main__":
    main()
