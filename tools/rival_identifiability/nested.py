"""Synthetic, participant-held-out reward versus information-feature comparison.

This compares stipulated predictors, not psychological or biological theories.
All quantities are binary-choice log scores in nats per trial.
"""
from __future__ import annotations

import argparse
import json
import math
import random
from collections import defaultdict
from dataclasses import asdict, dataclass
from itertools import product
from statistics import fmean
from typing import Sequence


@dataclass(frozen=True)
class Choice:
    participant: str
    context: str
    value: float       # action 1 minus action 0
    information: float
    nuisance: float    # observed before choice, same in both models
    choice: int


@dataclass(frozen=True)
class Predictor:
    beta: float
    weight: float
    nuisance_gain: float
    bias: float
    lapse: float

    def __post_init__(self) -> None:
        vals = (self.beta, self.weight, self.nuisance_gain, self.bias, self.lapse)
        if not all(math.isfinite(v) for v in vals) or self.beta <= 0 or self.weight < 0 or not 0 <= self.lapse < 1:
            raise ValueError("invalid predictor parameters")

    def probability(self, row: Choice) -> float:
        z = self.beta * (row.value + self.weight * row.information) + self.nuisance_gain * row.nuisance + self.bias
        if not math.isfinite(z):
            raise ValueError("finite logit required")
        if z >= 0:
            p = 1 / (1 + math.exp(-z))
        else:
            e = math.exp(z)
            p = e / (1 + e)
        return (1 - self.lapse) * p + self.lapse / 2


def _participant_id(raw: str) -> str:
    """Canonicalize surrounding whitespace only; IDs remain case-sensitive."""
    if not isinstance(raw, str) or not raw.strip():
        raise ValueError("participant identity required")
    return raw.strip()


def _ordered(rows: Sequence[Choice]) -> list[Choice]:
    # Stable grouping and arithmetic independent of input/insertion order.
    return sorted(rows, key=lambda r: (_participant_id(r.participant), r.value,
                                      r.information, r.nuisance, r.choice))


def _validate(rows: Sequence[Choice], context: str) -> None:
    if not rows:
        raise ValueError("nonempty choices required")
    for row in rows:
        if not isinstance(row, Choice):
            raise ValueError("participant identity required")
        _participant_id(row.participant)
        if row.context != context or type(row.choice) is not int or row.choice not in (0, 1):
            raise ValueError(f"expected binary choices in {context} context")
        if not all(math.isfinite(v) for v in (row.value, row.information, row.nuisance)):
            raise ValueError("finite features required")


def simulate(rng: random.Random, *, prefix: str, context: str, participants: int,
             trials: int, information_weight: float) -> list[Choice]:
    """Vary sensitivity, side bias, lapse and nuisance effects by participant.

    Information and value are correlated in training but decorrelate at
    transfer. An observed nuisance also correlates with information. Random
    effects are not provided to the fitted models.
    """
    if not prefix or context not in ("train", "transfer") or participants < 1 or trials < 1:
        raise ValueError("invalid simulation settings")
    if not math.isfinite(information_weight) or information_weight < 0:
        raise ValueError("invalid information weight")
    rows = []
    for subject in range(participants):
        beta = math.exp(rng.gauss(0.35, 0.25))
        bias = rng.gauss(0, 0.45)
        gain = rng.gauss(0.7, 0.15)
        lapse = rng.uniform(0.01, 0.09)
        policy = Predictor(beta, information_weight, gain, bias, lapse)
        for _ in range(trials):
            value = rng.gauss(0, 1)
            rho = 0.85 if context == "train" else -0.25
            info = rho * value + math.sqrt(1 - rho * rho) * rng.gauss(0, 1)
            nuisance = 0.5 * info + math.sqrt(0.75) * rng.gauss(0, 1)
            row = Choice(f"{prefix}-{subject:04d}", context, value, info, nuisance, 0)
            rows.append(Choice(row.participant, context, value, info, nuisance,
                               int(rng.random() < policy.probability(row))))
    return rows


def _log_score(row: Choice, policy: Predictor) -> float:
    p = policy.probability(row)
    return math.log(max(p if row.choice else 1 - p, 1e-300))


def fit_nested(train: Sequence[Choice]) -> tuple[Predictor, Predictor]:
    """Fit both models on the same training rows and shared nuisance grid.

    The reward-only model is exactly the weight-zero subset. Selection uses
    participant-balanced training log score; ties prefer the smaller weight.
    """
    _validate(train, "train")
    train = _ordered(train)
    counts: dict[str, int] = defaultdict(int)
    for row in train:
        counts[_participant_id(row.participant)] += 1
    weights = {p: 1 / (n * len(counts)) for p, n in counts.items()}
    best_reward = best_info = None
    reward_score = info_score = -math.inf
    for weight, beta, gain, bias, lapse in product(
        (0.0, 0.5, 1.0, 2.0), (0.5, 1.0, 2.0, 4.0),
        (-0.75, 0.0, 0.75, 1.5), (-0.5, 0.0, 0.5), (0.0, 0.04, 0.12),
    ):
        policy = Predictor(beta, weight, gain, bias, lapse)
        score = math.fsum(weights[_participant_id(row.participant)] * _log_score(row, policy) for row in train)
        if weight == 0 and score > reward_score:
            best_reward, reward_score = policy, score
        if score > info_score:
            best_info, info_score = policy, score
    assert best_reward is not None and best_info is not None
    return best_reward, best_info


def _quantile(values: list[float], q: float) -> float:
    pos = (len(values) - 1) * q
    lo = int(pos)
    return values[lo] + (values[min(lo + 1, len(values) - 1)] - values[lo]) * (pos - lo)


def classify_interval(low: float, high: float, margin: float) -> str:
    """A prespecified practical margin, not a test of model identity."""
    if not all(math.isfinite(v) for v in (low, high, margin)) or low > high or margin < 0:
        raise ValueError("invalid interval or margin")
    if low > margin:
        return "INCREMENTAL_PREDICTION"
    if high < -margin:
        return "REWARD_PREDICTS_BETTER"
    if low >= -margin and high <= margin:
        return "ABSTAIN_PRACTICAL_TIE"
    return "ABSTAIN_UNCERTAIN"


def evaluate_nested(train: Sequence[Choice], test: Sequence[Choice], *, seed: int = 0,
                    bootstrap: int = 1000, margin: float = 0.01) -> dict:
    _validate(train, "train")
    _validate(test, "transfer")
    if {_participant_id(r.participant) for r in train} & {_participant_id(r.participant) for r in test}:
        raise ValueError("training and held-out participants must be disjoint")
    if bootstrap < 100:
        raise ValueError("at least 100 bootstrap draws required")
    reward, info = fit_nested(train)
    scores: dict[str, list[tuple[float, float]]] = defaultdict(list)
    for row in _ordered(test):
        scores[_participant_id(row.participant)].append((_log_score(row, reward), _log_score(row, info)))
    if len(scores) < 5:
        raise ValueError("at least five held-out participants required")
    paired = [(fmean(a for a, _ in scores[p]), fmean(b for _, b in scores[p])) for p in sorted(scores)]
    differences = [b - a for a, b in paired]
    rng = random.Random(seed)
    draws = sorted(fmean(rng.choices(differences, k=len(differences))) for _ in range(bootstrap))
    low, high = _quantile(draws, 0.025), _quantile(draws, 0.975)
    return {
        "reward_policy": asdict(reward), "information_policy": asdict(info),
        "train_participants": len({_participant_id(r.participant) for r in train}), "test_participants": len(scores),
        "reward_log_score": fmean(a for a, _ in paired), "information_log_score": fmean(b for _, b in paired),
        "increment_nats_per_trial": fmean(differences), "participant_bootstrap_95_ci": [low, high],
        "margin_nats_per_trial": margin, "decision": classify_interval(low, high, margin),
        "uncertainty_scope": "held-out participants conditional on fitted models; excludes training uncertainty",
        "scientific_pass": False,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--seed", type=int, default=731921)
    args = parser.parse_args()
    results = {}
    for name, weight in (("reward_only", 0.0), ("information_feature", 1.0)):
        rng = random.Random(args.seed)
        train = simulate(rng, prefix="train", context="train", participants=24, trials=24, information_weight=weight)
        test = simulate(rng, prefix="test", context="transfer", participants=16, trials=24, information_weight=weight)
        results[name] = evaluate_nested(train, test, seed=args.seed)
    print(json.dumps({"seed": args.seed, "synthetic_only": True, "results": results}, indent=2, allow_nan=False))


if __name__ == "__main__":
    main()
