"""Seeded synthetic binary-choice benchmark. No external data or network."""
from __future__ import annotations

import argparse
import json
import math
import random
from dataclasses import asdict, dataclass
from itertools import combinations

from .minimax import Policy, minimax_separation, observational_classes
from .models import _validate_tolerance, probabilities

MODELS = ("ai", "information_rl", "reward_rl")
BETAS = (0.5, 1.0, 2.0, 4.0)
WEIGHTS = (0.0, 0.5, 1.0, 2.0)
# Numerical score equality only; not a statistical identification threshold.
TIE_TOL = 1e-9


def design_diagnostics() -> dict:
    """Compare restricted nuisance sets on a fixed train/transfer design."""
    design = [((0.0, v), (0.0, i)) for v in (-1.0, 0.0, 1.0)
              for i in ((v + 1) / 2, (1 - v) * 0.75)]
    def grid(model: str, weights: tuple[float, ...]) -> list[Policy]:
        return [Policy(model, b, w, l) for b in BETAS for w in weights
                for l in (0.0, 0.02, 0.1)]

    ai = grid("ai", WEIGHTS)
    info = grid("information_rl", WEIGHTS)
    reward = grid("reward_rl", (0.0,))
    positive_weight_ai = grid("ai", WEIGHTS[1:])
    return {
        "ai_vs_information_rl": asdict(minimax_separation(design, ai, info)),
        "ai_vs_reward_rl": asdict(minimax_separation(design, ai, reward)),
        "positive_weight_ai_vs_reward_rl": asdict(
            minimax_separation(design, positive_weight_ai, reward)),
    }


@dataclass(frozen=True)
class Trial:
    value: tuple[float, float]
    information: tuple[float, float]
    choice: int
    context: str


def generate(rng: random.Random, model: str, n: int, *, context: str,
             beta: float = 2.0, weight: float = 1.0,
             lapse: float = 0.02) -> list[Trial]:
    """Features are stipulated utilities, not fitted neural quantities."""
    if model not in MODELS or n < 1 or context not in ("train", "transfer"):
        raise ValueError("invalid generator settings")
    if not 0 <= lapse < 1:
        raise ValueError("invalid lapse")
    rows = []
    for _ in range(n):
        # Deliberately confound the features in training; reverse their
        # relationship at transfer to test extrapolation without refitting.
        v = rng.choice((-1.0, -0.5, 0.0, 0.5, 1.0))
        i = (v + 1.0) / 2 if context == "train" else (1.0 - v) * 0.75
        sign = rng.choice((-1.0, 1.0))
        value = (0.0, sign * v)
        info = (0.0, sign * i)
        p = probabilities(value, info, model=model, beta=beta, weight=weight)[1]
        p = (1 - lapse) * p + lapse * 0.5
        rows.append(Trial(value, info, int(rng.random() < p), context))
    return rows


def log_likelihood(rows: list[Trial], model: str, beta: float,
                   weight: float, lapse: float) -> float:
    if not 0 <= lapse < 1:
        raise ValueError("invalid lapse")
    total = 0.0
    for row in rows:
        if row.choice not in (0, 1):
            raise ValueError("binary choices required")
        p = probabilities(row.value, row.information, model=model,
                          beta=beta, weight=weight)[row.choice]
        p = (1 - lapse) * p + lapse / 2
        total += math.log(max(p, 1e-300))
    return total


def fit(rows: list[Trial], model: str) -> tuple[float, float, float]:
    if not rows or any(r.context != "train" for r in rows):
        raise ValueError("fit requires nonempty training-only trials")
    weights = (0.0,) if model == "reward_rl" else WEIGHTS
    # The same lapse grid is available to every model.
    candidates = [(log_likelihood(rows, model, b, w, l), b, w, l)
                  for b in BETAS for w in weights for l in (0.0, 0.02, 0.1)]
    best_score = max(c[0] for c in candidates)
    # Prefer the nested, smaller-weight model when the likelihood cannot
    # distinguish candidates. Tuple max previously favored larger weights.
    _, beta, weight, lapse = min((c for c in candidates if best_score - c[0] <= TIE_TOL),
                                key=lambda c: (c[2], c[1], c[3]))
    return beta, weight, lapse


def decide(scores: dict[str, float], tol: float = TIE_TOL, *,
           equivalent_pairs: tuple[tuple[str, str], ...] = ()) -> str:
    """Abstain on numerical ties or a structurally aliased leading model."""
    tol = _validate_tolerance(tol)
    if not scores or not all(math.isfinite(s) for s in scores.values()):
        raise ValueError("finite scores and nonnegative tolerance required")
    best = max(scores.values())
    winners = [m for m, score in scores.items() if best - score <= tol]
    if len(winners) != 1:
        return "ABSTAIN"
    winner = winners[0]
    # These implementations define the same policy family. A score discrepancy
    # cannot identify one of them when both are in the comparison.
    if winner in ("ai", "information_rl") and {"ai", "information_rl"} <= scores.keys():
        return "ABSTAIN"
    if any(winner in pair and all(m in scores for m in pair)
           for pair in equivalent_pairs):
        return "ABSTAIN"
    return winner


def run_benchmark(seed: int = 731921, repetitions: int = 20,
                  train_n: int = 80, test_n: int = 60) -> dict:
    if min(repetitions, train_n, test_n) < 1:
        raise ValueError("positive counts required")
    rng = random.Random(seed)
    columns = (*MODELS, "ABSTAIN")
    confusion = {m: dict.fromkeys(columns, 0) for m in MODELS}
    heldout = {m: {k: 0.0 for k in MODELS} for m in MODELS}
    class_counts = {m: {} for m in MODELS}
    for truth in MODELS:
        for _ in range(repetitions):
            train = generate(rng, truth, train_n, context="train")
            test = generate(rng, truth, test_n, context="transfer")
            scores = {}
            policies = {}
            for model in MODELS:
                params = fit(train, model)
                policies[model] = Policy(model, *params)
                scores[model] = log_likelihood(test, model, *params)
                heldout[truth][model] += scores[model] / (test_n * repetitions)
            groups = observational_classes([(r.value, r.information) for r in test],
                                           [policies[m] for m in MODELS])
            named_groups = tuple(tuple(MODELS[i] for i in group) for group in groups)
            partition = " | ".join(" = ".join(group) for group in named_groups)
            class_counts[truth][partition] = class_counts[truth].get(partition, 0) + 1
            aliases = tuple(pair for group in named_groups for pair in combinations(group, 2))
            confusion[truth][decide(scores, equivalent_pairs=aliases)] += 1
    return {"seed": seed, "repetitions": repetitions, "train_n": train_n,
            "test_n": test_n, "models": MODELS, "confusion": confusion,
            "mean_heldout_log_score_per_trial": heldout,
            "heldout_design_equivalence_class_counts": class_counts,
            "design_minimax_diagnostics": design_diagnostics(),
            "scope": "synthetic fixed-feature implementations only",
            "scientific_pass": False, "asankhata_firewall_intact": True}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--seed", type=int, default=731921)
    parser.add_argument("--repetitions", type=int, default=20)
    args = parser.parse_args()
    print(json.dumps(run_benchmark(args.seed, args.repetitions), indent=2,
                     sort_keys=True, allow_nan=False))


if __name__ == "__main__":
    main()
