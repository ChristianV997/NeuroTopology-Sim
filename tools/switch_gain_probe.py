"""Synthetic switch dynamics: two restricted models, not unique mechanisms.

Both have the same steady-state gain. One relaxes to the new gain after a
cue switch, the other changes immediately. A dynamic gain model can exactly
imitate the relaxation; no general active-inference identification follows.
"""
from math import isfinite


def trajectory(targets, initial, rate=None):
    if not targets or not isfinite(initial):
        raise ValueError("finite initial state and nonempty targets required")
    if rate is not None and not (isfinite(rate) and 0 < rate <= 1):
        raise ValueError("rate must be in (0, 1]")
    state = initial
    result = []
    for target in targets:
        if not isfinite(target):
            raise ValueError("finite target required")
        state = target if rate is None else state + rate * (target - state)
        result.append(state)
    return result


def squared_error(observed, predicted):
    if not observed or len(observed) != len(predicted):
        raise ValueError("aligned nonempty trajectories required")
    return sum((a-b)**2 for a,b in zip(observed, predicted))


def example():
    targets = [1., 1., 2., 2., 2., 1., 1., 1.]
    slow = trajectory(targets, 1., .4)
    immediate = trajectory(targets, 1.)
    return {"slow": slow, "immediate": immediate,
            "restricted_immediate_error": squared_error(slow, immediate),
            "dynamic_gain_error": squared_error(slow, trajectory(targets, 1., .4)),
            "scope": "synthetic_restricted_models_only"}


if __name__ == "__main__":
    import json
    print(json.dumps(example(), indent=2, allow_nan=False))
