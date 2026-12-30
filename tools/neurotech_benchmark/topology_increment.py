"""Do topology features add anything over ordinary EEG and body signals on unseen people?

Both models are fitted leave-one-participant-out on identical epochs. The baseline
gets ordinary EEG features (band power and pairwise correlations) plus body
signals; the augmented model gets the same plus persistent-homology features. The
LOSO gains are descriptive. Overlapping training folds do not support an
independent paired sign-flip test. Shuffled features are diagnostics only.
Persistence is derived from the baseline correlation matrix: a fitted-model gain
may reflect useful representation, not independent information.

``synthetic`` checks the harness on data with planted structure. ``features`` runs
it on a local ``.npz`` with ``epochs`` (epoch, channel, time), ``sfreq``, ``body``
(epoch, signal), ``labels`` (0/1) and ``participants``. Nothing is downloaded, and
no result here is evidence about awareness.

    python -m tools.neurotech_benchmark.topology_increment synthetic --seeds 20
    python -m tools.neurotech_benchmark.topology_increment features --input FILE.npz
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

import numpy as np

SCHEMA_VERSION = "NTS.TopologyIncrement.v2"
BANDS_HZ = ((4.0, 8.0), (8.0, 13.0), (13.0, 30.0))
SCENARIOS = ("topology", "eeg_only", "body_confound", "null")
MIN_PARTICIPANTS = 6  # minimum participant coverage for descriptive LOSO diagnostics
ADDS, NO_GAIN = "TOPOLOGY_ADDS", "NO_INCREMENTAL_GAIN"
ABSTAIN = "ABSTAIN"


def _array(value, *, dtype=None):
    """Reject missing masked entries before ndarray conversion discards masks."""
    if np.ma.isMaskedArray(value) and np.ma.getmaskarray(value).any():
        raise ValueError("masked entries are not supported")
    return np.asarray(value, dtype=dtype)


def _epochs(X) -> np.ndarray:
    X = _array(X, dtype=np.float64)
    if X.ndim != 3 or min(X.shape) < 1 or X.shape[1] < 3 or not np.isfinite(X).all():
        raise ValueError("finite (epoch, channel, time) array with at least three channels required")
    if np.any(X.std(axis=-1) <= 0):
        raise ValueError("constant channel in an epoch")
    return X


def ordinary_features(X, sfreq: float) -> np.ndarray:
    """Log band power per channel and every pairwise correlation."""
    X = _epochs(X)
    rate = _array(sfreq, dtype=np.float64)
    if rate.ndim != 0 or not np.isfinite(rate) or rate <= 0:
        raise ValueError("sfreq must be a positive finite scalar")
    sfreq = float(rate)
    freqs = np.fft.rfftfreq(X.shape[-1], 1 / sfreq)
    masks = [(freqs >= lo) & (freqs < hi) for lo, hi in BANDS_HZ]
    if not all(mask.any() for mask in masks):
        raise ValueError("sampling rate and epoch length must resolve every band")
    power = np.abs(np.fft.rfft(X - X.mean(axis=-1, keepdims=True), axis=-1)) ** 2 / X.shape[-1] ** 2
    bands = [np.log(np.maximum(power[..., mask].sum(axis=-1), np.finfo(float).tiny)) for mask in masks]
    upper = np.triu_indices(X.shape[1], 1)
    pairs = np.stack([np.corrcoef(epoch)[upper] for epoch in X])
    return np.column_stack([*bands, pairs])


def topology_features(X) -> np.ndarray:
    """H0 and H1 persistence summaries of each epoch's correlation distances.

    The values do not depend on the order of the channels.
    """
    from ripser import ripser

    rows = []
    for epoch in _epochs(X):
        distance = np.sqrt(np.clip(2 * (1 - np.corrcoef(epoch)), 0, 4))
        np.fill_diagonal(distance, 0.0)
        diagrams = ripser(distance, distance_matrix=True, maxdim=1)["dgms"]
        h0, h1 = (d[np.isfinite(d[:, 1]), 1] - d[np.isfinite(d[:, 1]), 0] for d in diagrams)
        rows.append([h0.sum(), h0.max(initial=0), h0.std() if len(h0) else 0.0,
                     float(len(h1)), h1.sum(), h1.max(initial=0)])
    return np.asarray(rows, dtype=np.float64)


def sign_flip_p(gains, *, draws: int = 20000, seed: int = 0) -> float:
    """Sign-flip tail under independent sign symmetry; not valid for LOSO folds."""
    gains = _array(gains, dtype=np.float64)
    n = len(gains)
    exact = n <= 16
    if exact:
        signs = ((np.arange(2 ** n)[:, None] >> np.arange(n)) & 1) * 2 - 1
    else:
        signs = np.random.default_rng(seed).choice((-1, 1), size=(draws, n))
    count = int(np.sum(signs @ gains >= gains.sum() - 1e-12))
    return count / len(signs) if exact else (count + 1) / (len(signs) + 1)


def _held_out_losses(features, labels, participants) -> np.ndarray:
    """Mean log loss of each participant under a model that never saw them."""
    from sklearn.linear_model import LogisticRegression
    from sklearn.pipeline import make_pipeline
    from sklearn.preprocessing import StandardScaler

    losses = []
    for person in np.unique(participants):
        test = participants == person
        if len(np.unique(labels[~test])) != 2:
            raise ValueError("every training fold must contain both labels")
        model = make_pipeline(StandardScaler(), LogisticRegression(max_iter=2000))
        model.fit(features[~test], labels[~test])
        probability = model.predict_proba(features[test])[np.arange(test.sum()), labels[test]]
        losses.append(float(-np.mean(np.log(np.clip(probability, 1e-12, 1)))))
    return np.asarray(losses)


def evaluate(ordinary, body, topology, labels, participants, *, alpha: float = 0.05,
             seed: int = 0, strata=None, blocks=None) -> dict:
    """Compare baseline and baseline-plus-topology on held-out participants."""
    ordinary, body, topology = (_array(v, dtype=np.float64) for v in (ordinary, body, topology))
    labels, participants = _array(labels), _array(participants)
    if body.ndim == 1:
        body = body[:, None]
    n = len(labels)
    for name, block in (("ordinary", ordinary), ("body", body), ("topology", topology)):
        if block.ndim != 2 or len(block) != n or not block.shape[1] or not np.isfinite(block).all():
            raise ValueError(f"{name} must be a finite (epoch, feature) array aligned with the labels")
    if labels.shape != (n,) or participants.shape != (n,) or not np.array_equal(np.unique(labels), [0, 1]):
        raise ValueError("binary 0/1 labels and one participant per epoch required")
    if participants.dtype.kind not in 'iuUS' or (
        participants.dtype.kind in 'US' and (
            np.any(np.char.str_len(participants) == 0)
            or np.any(np.char.strip(participants) != participants)
        )
    ):
        raise ValueError("canonical integer or string participant IDs required")
    labels = labels.astype(np.int64)
    people = np.unique(participants)
    if len(people) < MIN_PARTICIPANTS:
        raise ValueError(f"at least {MIN_PARTICIPANTS} participants required")

    if (strata is None) != (blocks is None):
        raise ValueError("strata and blocks must be supplied together")
    if blocks is not None:
        from .block_null import permute_blocks
        shuffled, _ = permute_blocks(topology, participants, strata, blocks, seed=seed)
        null_scheme = "within_participant_stratum_blocks"
    else:
        rng = np.random.default_rng(seed)
        shuffled = topology.copy()
        for person in people:
            rows = np.flatnonzero(participants == person)
            shuffled[rows] = topology[rng.permutation(rows)]
        null_scheme = "within_participant_rows_diagnostic"

    baseline = np.column_stack([ordinary, body])
    before = _held_out_losses(baseline, labels, participants)
    after = _held_out_losses(np.column_stack([baseline, topology]), labels, participants)
    control = _held_out_losses(np.column_stack([baseline, shuffled]), labels, participants)
    gains, control_gains = before - after, before - control
    # LOSO training sets overlap. Block-preserving feature shuffles do not
    # make fold gains independent or establish their joint sign symmetry.
    return {
        "schema_version": SCHEMA_VERSION,
        "evidence_class": "DIAGNOSTIC_FLOAT_ONLY",
        "verdict": ABSTAIN,
        "inference_status": "overlapping_loso_folds",
        "topology_information_status": "not_established_by_array_comparison",
        "participants": len(people), "epochs": n, "alpha": alpha,
        "baseline_log_loss": float(before.mean()), "augmented_log_loss": float(after.mean()),
        "gain": float(gains.mean()), "p_value": None,
        "participants_improved": int(np.sum(gains > 0)),
        "shuffled_topology_gain": float(control_gains.mean()),
        "null_scheme": null_scheme,
        "shuffled_topology_p_value": None,
        "participant_gains": {str(person): float(gain) for person, gain in zip(people, gains)},
        "scientific_pass": False,
    }


def _ring_sources(noise, order, two_rings: bool) -> np.ndarray:
    """Channels that each share one source with a neighbour, closed into rings.

    One ring of eight and two rings of four have the same number of correlated
    pairs, the same correlation per pair and the same power per channel.
    """
    following = [1, 2, 3, 0, 5, 6, 7, 4] if two_rings else [1, 2, 3, 4, 5, 6, 7, 0]
    signals = (noise + noise[following]) / np.sqrt(2)
    return signals[order]


def planted_data(scenario: str, *, participants: int = 12, epochs: int = 20,
                 sfreq: float = 128.0, seconds: float = 8.0, seed: int = 0) -> dict:
    """Made-up recordings whose true answer is known.

    ``topology``: only the ring structure carries the label. ``eeg_only``: only
    the amplitude does. ``body_confound``: body signals carry the label and the
    structure follows the recorded respiration. ``null``: nothing does. Each participant has their
    own channel order, so single correlations do not carry over between people.
    """
    if scenario not in SCENARIOS:
        raise ValueError(f"scenario must be one of {SCENARIOS}")
    rng = np.random.default_rng(seed)
    samples = int(sfreq * seconds)
    X, body, labels, people = [], [], [], []
    for person in range(participants):
        order = rng.permutation(8)
        state = rng.permutation(np.arange(epochs) % 2)
        for label in state:
            respiration = rng.normal(14, 1) + (3.0 * label if scenario == "body_confound" else 0.0)
            heart = rng.normal(65, 4) + (20.0 * label if scenario == "body_confound" else 0.0)
            structure = int(rng.integers(2))
            if scenario == "topology":
                structure = int(label)
            elif scenario == "body_confound":
                # Driven by the measured signal, so nothing beyond it reaches the label.
                structure = int(respiration + rng.normal(0, 0.5) > 15.5)
            signal = _ring_sources(rng.normal(size=(8, samples)), order, bool(structure))
            if scenario == "eeg_only" and label:
                signal = signal * 1.15
            X.append(signal)
            body.append((respiration, heart))
            labels.append(int(label))
            people.append(f"p{person:02d}")
    return {"epochs": np.asarray(X), "sfreq": sfreq, "body": np.asarray(body),
            "labels": np.asarray(labels), "participants": np.asarray(people)}


def run(data: dict, *, alpha: float = 0.05, seed: int = 0) -> dict:
    """Extract both feature sets from ``data`` and compare them."""
    # Joined body features explicitly record shared or reused rows. Do not
    # silently run a weakened body baseline in this case, even descriptively.
    if "body_rows_shared" in data:
        flag = _array(data["body_rows_shared"])
        if flag.shape != () or flag.dtype.kind != "b" or bool(flag):
            raise ValueError("body row sharing must be explicitly false")
    if "epochs_per_body_row" in data:
        counts = _array(data["epochs_per_body_row"])
        if (counts.shape != (len(data["labels"]),) or counts.dtype.kind not in "iu"
                or not np.all(counts == 1)):
            raise ValueError("body row reuse or invalid row counts")
    result = evaluate(ordinary_features(data["epochs"], data["sfreq"]), data["body"],
                      topology_features(data["epochs"]), data["labels"], data["participants"],
                      alpha=alpha, seed=seed, strata=data.get("strata"), blocks=data.get("blocks"))
    return {**result, "topology_information_status": "representation_derived_from_baseline_correlations"}


def calibrate(seeds: int = 20, *, alpha: float = 0.05, **options) -> dict:
    """Summarize descriptive gains and abstentions against known planted scenarios."""
    if type(seeds) is not int or seeds < 1:
        raise ValueError("at least one seed required")
    report = {}
    for scenario in SCENARIOS:
        results = [run(planted_data(scenario, seed=seed, **options), alpha=alpha, seed=seed)
                   for seed in range(seeds)]
        report[scenario] = {
            "planted_answer": ADDS if scenario == "topology" else NO_GAIN,
            "expected_inferential_verdict": ABSTAIN,
            "reported_abstentions": sum(r["verdict"] == ABSTAIN for r in results),
            "reported_adds": sum(r["verdict"] == ADDS for r in results), "seeds": seeds,
            "mean_gain": float(np.mean([r["gain"] for r in results])),
        }
    return {"schema_version": SCHEMA_VERSION, "synthetic": True, "alpha": alpha,
            "scenarios": report, "scientific_pass": False}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("command", choices=("synthetic", "features"))
    parser.add_argument("--input")
    parser.add_argument("--output")
    parser.add_argument("--seeds", type=int, default=20)
    parser.add_argument("--alpha", type=float, default=0.05)
    args = parser.parse_args(argv)
    if args.command == "synthetic":
        report = calibrate(args.seeds, alpha=args.alpha)
    else:
        if not args.input:
            parser.error("features needs --input")
        with np.load(args.input, allow_pickle=False) as data:
            report = run({key: data[key] for key in data.files}, alpha=args.alpha)
    text = json.dumps(report, indent=2, sort_keys=True, allow_nan=False)
    if args.output:
        Path(args.output).parent.mkdir(parents=True, exist_ok=True)
        Path(args.output).write_text(text, encoding="utf-8")
    print(text)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
