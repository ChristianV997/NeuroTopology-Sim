"""Deterministic artificial signals for integration smoke tests, not EEG evidence."""
import numpy as np


def make_demo(seed=7):
    rng = np.random.default_rng(seed)
    people = tuple(f"p{i:02}" for i in range(6))
    t = np.arange(128) / 128
    X, y, ids = [], [], []
    for person in people:
        for label in (0, 1, 0, 1):
            signal = rng.normal(0, 0.2, (4, len(t)))
            signal[0] += np.sin(2 * np.pi * (10 + 6 * label) * t)
            signal[1] += np.sin(2 * np.pi * 10 * t + 0.4)
            X.append(signal)
            y.append(label)
            ids.append(person)
    return ((np.asarray(X), np.asarray(y), tuple(ids)),
            dict(channel_ids=("C1", "C2", "C3", "C4"), reference="synthetic",
                 units="arbitrary", sfreq=128.0, dataset_id="synthetic-demo",
                 held_out={"fold-a": people[:3], "fold-b": people[3:]}))
