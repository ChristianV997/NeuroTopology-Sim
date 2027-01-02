"""Synthetic counterexample: lower missing-channel MSE need not preserve decisions.

Two observed proxy channels predict two withheld channels. The frozen decoder
uses the low-amplitude withheld channel. No model is fit to EEG here.
"""
import random


def experiment(n=200, seed=44):
    if n <= 0 or n % 2:
        raise ValueError("positive even sample count required")
    rng = random.Random(seed)
    labels = [-1, 1] * (n // 2)
    rng.shuffle(labels)
    # Observed proxies are noisy but sufficient for this constructed example.
    # Withheld targets: high-amplitude nuisance and low-amplitude signal.
    rows = [(rng.uniform(-10, 10), y, 0.01*y) for y in labels]
    result = {}
    for name in ("nuisance_first", "signal_first"):
        squared, correct, changed = 0.0, 0, 0
        for observed_nuisance, y, observed_proxy in rows:
            # The proxy is deliberately perfectly informative in this toy;
            # neither reconstruction receives y. Real proxies need validation.
            truth = (observed_nuisance, observed_proxy)
            reconstruction = ((observed_nuisance, 0.0) if name == "nuisance_first"
                              else (0.0, observed_proxy))
            squared += sum((a-b)**2 for a, b in zip(truth, reconstruction))
            full_prediction = 1 if truth[1] >= 0 else -1
            prediction = 1 if reconstruction[1] >= 0 else -1
            correct += prediction == y
            changed += prediction != full_prediction
        result[name] = {"missing_channel_mse": squared/(2*n),
                        "accuracy": correct/n, "prediction_change_rate": changed/n}
    return result


if __name__ == "__main__":
    print(experiment())
