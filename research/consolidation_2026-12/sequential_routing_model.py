"""Finite synthetic memory/routing model with reactive recognition probes.

Known rational parameters only. No human or neural data; no fitted mechanism.
At each trial: latent availability -> optional recognition response -> action ->
next availability. The probe may change the next transition, not the past state.
"""
from fractions import Fraction as F
from itertools import product


def prob(x):
    x = F(x)
    if not 0 <= x <= 1:
        raise ValueError('probability outside [0,1]')
    return x


def bern(p, y):
    if y not in (0, 1):
        raise ValueError('binary outcome required')
    return p if y else 1-p


def emission(m, row, g, sensitivity, false_alarm):
    probe, report, relevant, action = row
    if probe not in (0, 1) or relevant not in (0, 1):
        raise ValueError('binary design required')
    if (probe and report not in (0, 1)) or (not probe and report is not None):
        raise ValueError('report must be observed exactly when requested')
    report_p = bern(sensitivity if m else false_alarm, report) if probe else F(1)
    # Baseline old-action probability 1/2; availability adds influence only
    # when the old association is relevant. g is an increment, bounded by 1/2.
    action_p = F(1,2) + m*relevant*g
    return report_p * bern(action_p, action)


def likelihood(rows, initial=F(1,2), persistence=F(4,5), refresh=F(1,2),
               g=F(1,4), sensitivity=F(9,10), false_alarm=F(1,10)):
    initial, persistence, refresh, g, sensitivity, false_alarm = map(
        prob, (initial,persistence,refresh,g,sensitivity,false_alarm))
    if g > F(1,2):
        raise ValueError('action increment exceeds available probability')
    alpha = (1-initial, initial)
    for probe, report, relevant, action in rows:
        row = probe, report, relevant, action
        weighted = [alpha[m]*emission(m,row,g,sensitivity,false_alarm) for m in (0,1)]
        # Without refresh, available memories persist with probability p;
        # unavailable memories stay unavailable. A probe restores an unavailable
        # memory with probability refresh before the next trial.
        next_one = [refresh if probe else F(0), persistence]
        alpha = tuple(sum(weighted[m]*bern(next_one[m], target) for m in (0,1))
                      for target in (0,1))
    return sum(alpha)


def enumerate_likelihood(rows, initial=F(1,2), persistence=F(4,5), refresh=F(1,2),
                         g=F(1,4), sensitivity=F(9,10), false_alarm=F(1,10)):
    """Independent path enumeration for small synthetic tests."""
    if len(rows) > 12:
        raise ValueError('bounded enumeration only')
    total = F(0)
    for states in product((0,1), repeat=len(rows)+1):
        w = bern(initial, states[0])
        for t, row in enumerate(rows):
            w *= emission(states[t],row,g,sensitivity,false_alarm)
            p = persistence if states[t] else (refresh if row[0] else F(0))
            w *= bern(p, states[t+1])
        total += w
    return total


if __name__ == '__main__':
    rows = [(1,1,1,1),(0,None,1,0),(1,0,0,1)]
    print('forward', likelihood(rows), 'enumerated', enumerate_likelihood(rows))
