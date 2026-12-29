"""Synthetic sequential prediction comparison, not mechanism identification.

Each choice precedes the current binary evidence. The fixed-rate predictor
updates toward that evidence; the Bayesian predictor filters a two-state
environment with known reset hazard and observation reliability. At reset the
state is redrawn uniformly, not necessarily switched. Both use the same choice
link and beta/lapse grids, fitted separately. Evidence is exogenous and observed
after either choice. Short histories can confound rate and temperature; lapse
can further trade off with sensitivity. Neither parameters nor mechanisms are
identified by a held-out score. No external I/O is needed.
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

from .benchmark import TIE_TOL
from .models import binary_log_probability
from .nested import classify_interval


@dataclass(frozen=True)
class Trial:
    participant: str
    step: int
    choice: int
    evidence: int  # revealed only AFTER this choice


@dataclass(frozen=True)
class Policy:
    kind: str  # fixed or bayes
    beta: float
    lapse: float
    alpha: float = 0.5  # used only by fixed

    def __post_init__(self) -> None:
        if (self.kind not in ('fixed', 'bayes') or
                not all(math.isfinite(x) for x in (self.beta, self.lapse, self.alpha)) or
                self.beta <= 0 or not 0 <= self.lapse < 1 or not 0 <= self.alpha <= 1):
            raise ValueError('invalid policy')


def _design(hazard: float, reliability: float) -> None:
    if not (math.isfinite(hazard) and 0 <= hazard <= 1 and
            math.isfinite(reliability) and 0.5 <= reliability < 1):
        raise ValueError('require hazard in [0,1], reliability in [0.5,1)')


def _groups(rows: Sequence[Trial]) -> dict[str, list[Trial]]:
    if not rows:
        raise ValueError('nonempty trials required')
    groups: dict[str, list[Trial]] = defaultdict(list)
    for row in rows:
        if (not isinstance(row, Trial) or not isinstance(row.participant, str) or
                not row.participant.strip() or type(row.step) is not int or row.step < 0 or
                type(row.choice) is not int or row.choice not in (0, 1) or
                type(row.evidence) is not int or row.evidence not in (0, 1)):
            raise ValueError('invalid trial')
        groups[row.participant.strip()].append(row)
    for trials in groups.values():
        trials.sort(key=lambda r: r.step)
        if [r.step for r in trials] != list(range(len(trials))):
            raise ValueError('steps must be unique and contiguous from zero')
    return dict(sorted(groups.items()))


def _initial(policy: Policy) -> float:
    # Bayesian state is log odds; fixed-rate state is a probability.
    return 0.0 if policy.kind == 'bayes' else 0.5


def _logadd(a: float, b: float) -> float:
    peak, small = max(a, b), min(a, b)
    return peak + math.log1p(math.exp(small - peak))


def _prior(posterior: float, policy: Policy, hazard: float) -> float:
    if policy.kind == 'fixed' or hazard == 0:
        return posterior
    if hazard == 1:
        return 0.0
    # Mix the two state probabilities in log space, retaining evidence even
    # when converting the posterior to a float probability would round to 1.
    log_p = -max(-posterior, 0) - math.log1p(math.exp(-abs(posterior)))
    log_q = -max(posterior, 0) - math.log1p(math.exp(-abs(posterior)))
    keep, reset = math.log1p(-hazard / 2), math.log(hazard) - math.log(2)
    return _logadd(keep + log_p, reset + log_q) - _logadd(reset + log_p, keep + log_q)


def _update(prior: float, evidence: int, policy: Policy, reliability: float) -> float:
    if policy.kind == 'fixed':
        return (1 - policy.alpha) * prior + policy.alpha * evidence
    log_likelihood_ratio = math.log(reliability) - math.log1p(-reliability)
    return prior + (log_likelihood_ratio if evidence else -log_likelihood_ratio)


def _logit(prior: float, policy: Policy) -> float:
    contrast = math.tanh(prior / 2) if policy.kind == 'bayes' else 2 * prior - 1
    return policy.beta * contrast


def forecasts(rows: Sequence[Trial], policy: Policy, *, hazard: float,
              reliability: float) -> dict[str, tuple[float, ...]]:
    """P(choice=1) before each current evidence; reset at each participant."""
    _design(hazard, reliability)
    result = {}
    for participant, trials in _groups(rows).items():
        posterior = _initial(policy)
        predictions = []
        for row in trials:
            prior = _prior(posterior, policy, hazard)
            predictions.append(math.exp(binary_log_probability(_logit(prior, policy), 1, policy.lapse)))
            posterior = _update(prior, row.evidence, policy, reliability)
        result[participant] = tuple(predictions)
    return result


def _scores(groups: dict[str, list[Trial]], policy: Policy, hazard: float,
            reliability: float) -> dict[str, float]:
    scores = {}
    for participant, trials in groups.items():
        posterior = _initial(policy)
        terms = []
        for row in trials:
            prior = _prior(posterior, policy, hazard)
            terms.append(binary_log_probability(_logit(prior, policy), row.choice, policy.lapse))
            posterior = _update(prior, row.evidence, policy, reliability)
        scores[participant] = fmean(terms)
    return scores


def fit(rows: Sequence[Trial], kind: str, *, hazard: float, reliability: float) -> Policy:
    """Fit only on supplied training participants, with a shared beta/lapse grid."""
    _design(hazard, reliability)
    groups = _groups(rows)
    # Include the no-update control rather than forcing a response to noise.
    alphas = (0.0, 0.1, 0.3, 0.6, 1.0) if kind == 'fixed' else (0.5,)
    candidates = [Policy(kind, b, l, a) for a, b, l in product(alphas, (1., 2., 4.), (0., .05, .15))]
    scores = [(fmean(_scores(groups, p, hazard, reliability).values()), p) for p in candidates]
    best = max(score for score, _ in scores)
    # Numerical ties are not evidence for a more responsive policy.
    return min((p for score, p in scores if best - score <= TIE_TOL),
               key=lambda p: (p.alpha, p.beta, p.lapse))


def _quantile(values: list[float], q: float) -> float:
    pos = (len(values) - 1) * q
    i = int(pos)
    return values[i] + (pos - i) * (values[min(i + 1, len(values) - 1)] - values[i])


def evaluate(train: Sequence[Trial], test: Sequence[Trial], *, hazard: float,
             reliability: float, seed: int = 0, bootstrap: int = 1000,
             margin: float = 0.01) -> dict:
    """Score frozen policies on disjoint participants; no mechanism verdict.

    The paired bootstrap is conditional on fitted policies and excludes training
    uncertainty. Zero hazard cannot support a change-point interpretation.
    With at most two choices per participant, the Bayesian family has a
    fixed-rate equivalent on the entire test design (possibly off the fitted
    grid). A training horizon of at most two choices also cannot separately
    identify rate, sensitivity and lapse for longer-horizon extrapolation.
    These are conservative structural checks, not a general identifiability test.
    """
    _design(hazard, reliability)
    if type(bootstrap) is not int or bootstrap < 100 or not math.isfinite(margin) or margin < 0:
        raise ValueError('invalid bootstrap or margin')
    training, testing = _groups(train), _groups(test)
    if training.keys() & testing.keys():
        raise ValueError('training and test participants must be disjoint')
    fixed = fit(train, 'fixed', hazard=hazard, reliability=reliability)
    bayes = fit(train, 'bayes', hazard=hazard, reliability=reliability)
    fs = _scores(testing, fixed, hazard, reliability)
    bs = _scores(testing, bayes, hazard, reliability)
    fp = forecasts(test, fixed, hazard=hazard, reliability=reliability)
    bp = forecasts(test, bayes, hazard=hazard, reliability=reliability)
    identical = all(abs(a - b) <= 1e-12 for p in fp for a, b in zip(fp[p], bp[p]))
    differences = [bs[p] - fs[p] for p in testing]
    interval = None
    if hazard == 0:
        decision = 'ABSTAIN_ZERO_HAZARD'
    elif identical:
        decision = 'ABSTAIN_IDENTICAL_FORECASTS'
    elif len(differences) < 5:
        decision = 'ABSTAIN_INSUFFICIENT_PARTICIPANTS'
    elif max(map(len, testing.values())) <= 2:
        decision = 'ABSTAIN_SHORT_HORIZON_ALIAS'
    elif max(map(len, training.values())) <= 2:
        decision = 'ABSTAIN_SHORT_TRAINING_HORIZON'
    else:
        rng = random.Random(seed)
        draws = sorted(fmean(rng.choices(differences, k=len(differences))) for _ in range(bootstrap))
        interval = [_quantile(draws, .025), _quantile(draws, .975)]
        decision = {
            'INCREMENTAL_PREDICTION': 'BAYES_PREDICTS_BETTER',
            'REWARD_PREDICTS_BETTER': 'FIXED_PREDICTS_BETTER',
            'ABSTAIN_PRACTICAL_TIE': 'ABSTAIN_PRACTICAL_TIE',
            'ABSTAIN_UNCERTAIN': 'ABSTAIN_UNCERTAIN',
        }[classify_interval(*interval, margin)]
    return {'fixed_policy': asdict(fixed), 'bayes_policy': asdict(bayes),
            'train_participants': len(training), 'test_participants': len(testing),
            'fixed_log_score': fmean(fs.values()), 'bayes_log_score': fmean(bs.values()),
            'increment_nats_per_trial': fmean(differences), 'conditional_bootstrap_95_ci': interval,
            'margin_nats_per_trial': margin, 'decision': decision, 'mechanism_claim': False}


def simulate(rng: random.Random, *, prefix: str, participants: int, steps: int,
             truth: Policy, hazard: float, reliability: float) -> list[Trial]:
    """Generate evidence with probability hazard of a fresh uniform state draw."""
    _design(hazard, reliability)
    if not prefix.strip() or participants < 1 or steps < 1:
        raise ValueError('invalid simulation size or prefix')
    rows = []
    for subject in range(participants):
        state, posterior = rng.randrange(2), _initial(truth)
        for step in range(steps):
            if rng.random() < hazard:
                state = rng.randrange(2)
            prior = _prior(posterior, truth, hazard)
            p = math.exp(binary_log_probability(_logit(prior, truth), 1, truth.lapse))
            choice = int(rng.random() < p)
            evidence = state if rng.random() < reliability else 1 - state
            rows.append(Trial(f'{prefix.strip()}-{subject:04d}', step, choice, evidence))
            posterior = _update(prior, evidence, truth, reliability)
    return rows


def run_recovery(*, seed: int = 731921, repetitions: int = 10, hazard: float = .15,
                 reliability: float = .8) -> dict:
    """Aggregate synthetic held-out decisions, including all abstentions."""
    _design(hazard, reliability)
    if type(repetitions) is not int or repetitions < 1:
        raise ValueError('positive integer repetitions required')
    results = {}
    for kind in ('fixed', 'bayes'):
        rng = random.Random(seed)
        settings = dict(truth=Policy(kind, 2., .05, .3), hazard=hazard, reliability=reliability)
        counts: dict[str, int] = defaultdict(int)
        increments = []
        for _ in range(repetitions):
            train = simulate(rng, prefix='train', participants=24, steps=40, **settings)
            test = simulate(rng, prefix='test', participants=16, steps=40, **settings)
            result = evaluate(train, test, hazard=hazard, reliability=reliability, seed=rng.getrandbits(64))
            counts[result['decision']] += 1
            increments.append(result['increment_nats_per_trial'])
        results[kind] = {'decisions': dict(sorted(counts.items())),
                         'mean_increment_nats_per_trial': fmean(increments)}
    return {'synthetic_only': True, 'mechanism_claim': False, 'seed': seed,
            'repetitions': repetitions, 'hazard': hazard, 'reliability': reliability,
            'results': results}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--seed', type=int, default=731921)
    parser.add_argument('--repetitions', type=int, default=10)
    parser.add_argument('--hazard', type=float, default=.15)
    parser.add_argument('--reliability', type=float, default=.8)
    args = parser.parse_args()
    print(json.dumps(run_recovery(seed=args.seed, repetitions=args.repetitions,
                                  hazard=args.hazard, reliability=args.reliability),
                     indent=2, allow_nan=False))


if __name__ == '__main__':
    main()
