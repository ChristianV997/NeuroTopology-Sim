"""Does topology help tell deeper from shallower reported meditation on unseen people?

The preregistered test on ds008836. For each depth report it reads only the 60 s
of the recording that end 2 s before the report, as one byte range of the
EEGLAB ``.fdt`` file (float32, channels vary fastest), through the repository's
approved acquisition adapter, which deletes each range once it is read. The last
10 s are the EEG piece; the whole 60 s gives the body signals. Each recording
leaves one small feature file per reference.

Nothing runs against the dataset without a lock file that a person has marked
``locked`` and that matches the preregistration document byte for byte.

    python -m tools.neurotech_benchmark.depth_increment build --lock LOCK.json --out DIR
    python -m tools.neurotech_benchmark.depth_increment score --features DIR --second DIR2

A result here is not evidence about awareness.
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import io
import itertools
import json
import os
from collections import Counter
from dataclasses import dataclass
from functools import partial
from pathlib import Path
from typing import Callable, Mapping, Sequence

import numpy as np

from .ds008836_manifest import build_report_window_manifest
from .topology_increment import ADDS, evaluate, ordinary_features, topology_features

DATASET_ID = "ds008836"
DATASET_VERSION = "1.0.3"
BUCKET_URL = "https://s3.amazonaws.com/openneuro.org"
SFREQ = 500
EDGE_CHANNELS = ("T7", "T8", "TP7", "TP8", "TP9", "TP10", "FT7", "FT8", "FT9", "FT10")
BLINK_CHANNELS = ("Fp1", "Fp2", "Fpz", "AF7", "AF8")
MUSCLE_CHANNELS = ("EMG1", "EMG2", "EMG3", "EMG4")
BODY_CHANNELS = ("ECG", "RESP", "GSR", *MUSCLE_CHANNELS)
MIN_AUC_GAIN = 0.03


# ── layout and pieces ────────────────────────────────────────────────────────

def read_tsv(text: str) -> list[dict]:
    return list(csv.DictReader(io.StringIO(text), delimiter="\t"))


def sample_count(n_channels: int, fdt_size: int) -> int:
    """Samples in a ``.fdt`` file. A size that is not whole frames means a wrong layout."""
    frame = n_channels * 4
    if n_channels < 1 or fdt_size <= 0 or fdt_size % frame:
        raise ValueError("file size does not hold whole float32 samples of every channel")
    return fdt_size // frame


def shared_eeg_channels(tables: Sequence[Sequence[Mapping[str, str]]]) -> list[str]:
    """EEG channels marked good in every recording, in the first table's order."""
    good = [{row["name"] for row in table if row["type"] == "EEG" and row["status"] == "good"}
            for table in tables]
    return [row["name"] for row in tables[0] if all(row["name"] in names for names in good)]


@dataclass(frozen=True)
class Piece:
    body_start: int
    start: int
    stop: int  # exclusive
    label: int  # 1 is deeper (4-5), 0 is shallower (1-2)
    sapo: bool
    prompted: bool
    minutes: float
    previous_rating: int  # 0 when there is none
    window_id: str  # binds the post-QC row to its recording and report window


def plan_pieces(events: Sequence[Mapping[str, str]], *, participant: str, session: str,
                n_samples: int, window_s: float = 10.0, guard_s: float = 2.0,
                body_s: float = 60.0) -> tuple[list[Piece], Counter]:
    """The pieces to score and the reasons others were left out."""
    events = list(events)
    window, body = int(round(window_s * SFREQ)), int(round(body_s * SFREQ))
    if not 0 < window <= body:
        raise ValueError("the body history must be at least as long as the EEG piece")
    manifest = build_report_window_manifest(
        events, participant=participant, session=session, dataset_version=DATASET_VERSION,
        sfreq=SFREQ, n_samples=n_samples, window_samples=window,
        guard_samples=int(round(guard_s * SFREQ)))
    ratings = sorted((int(row["sample"]), int(row["depth"])) for row in events
                     if row.get("trial_type") == "depth_rating"
                     and row.get("depth") in ("1", "2", "3", "4", "5"))
    gaps = [int(row["sample"]) for row in events if row.get("trial_type") == "boundary"]
    pieces, reasons = [], Counter(item.reason for item in manifest.exclusions)
    for item in manifest.windows:
        first = item.stop - body
        if item.depth == 3:
            reasons["middle_rating"] += 1
        elif first < 0:
            reasons["short_body_history"] += 1
        elif any(first < gap <= item.stop for gap in gaps):
            reasons["gap_in_body_history"] += 1
        else:
            earlier = [rating for sample, rating in ratings if sample < item.start]
            pieces.append(Piece(
                first, item.start, item.stop, int(item.depth >= 4), item.block.startswith("sapo"),
                item.onset_type == "prompt_window_begin", item.start / SFREQ / 60,
                earlier[-1] if earlier else 0,
                hashlib.sha256(json.dumps(
                    [DATASET_ID, DATASET_VERSION, participant, session,
                     manifest.event_projection_sha256, item.start, item.stop,
                     item.onset_sample, item.depth_sample, item.anchor_sample,
                     item.block, item.onset_type, item.depth],
                    separators=(",", ":"), ensure_ascii=True
                ).encode("ascii")).hexdigest()))
    return pieces, reasons


# ── reading one byte range ───────────────────────────────────────────────────

def read_samples(fetch: Callable[[int, int], bytes], start: int, stop: int,
                 n_channels: int) -> np.ndarray:
    """``(channel, sample)`` for samples ``start`` to ``stop``."""
    data = fetch(start * n_channels * 4, (stop - start) * n_channels * 4)
    return np.frombuffer(data, dtype="<f4").reshape(stop - start, n_channels).T.astype(np.float64)


# ── comparison measures ──────────────────────────────────────────────────────

def _permutation_entropy(x: np.ndarray, order: int = 3) -> float:
    patterns = np.argsort(np.lib.stride_tricks.sliding_window_view(x, order), axis=1, kind="stable")
    codes = patterns @ (order ** np.arange(order))
    share = np.unique(codes, return_counts=True)[1] / len(codes)
    orders = len(list(itertools.permutations(range(order))))
    return float(-np.sum(share * np.log(share)) / np.log(orders))


def extra_eeg_features(x: np.ndarray, names: Sequence[str], sfreq: float) -> np.ndarray:
    """What the ordinary model gets beyond theta/alpha/beta power and channel pairs.

    Delta and gamma power, spectrum slope and permutation entropy per channel;
    simple summaries of the channel correlations; blink size at whichever front
    sensors were kept and high-frequency (muscle-like) power at the edge of the cap.
    """
    x = np.asarray(x, dtype=np.float64)
    names = list(names)
    front = [names.index(name) for name in BLINK_CHANNELS if name in names]
    edge = [names.index(name) for name in EDGE_CHANNELS if name in names]
    if not front or not edge:
        raise ValueError("front and edge sensors are needed for the eye and muscle measures")
    freqs = np.fft.rfftfreq(x.shape[1], 1 / sfreq)
    power = np.abs(np.fft.rfft(x - x.mean(axis=1, keepdims=True), axis=1)) ** 2 / x.shape[1] ** 2
    tiny = np.finfo(float).tiny
    delta, gamma = (np.log(np.maximum(power[:, (freqs >= lo) & (freqs < hi)].sum(axis=1), tiny))
                    for lo, hi in ((1.0, 4.0), (30.0, 45.0)))
    fit = (freqs >= 2) & (freqs <= 40)
    slope = np.polyfit(np.log(freqs[fit]), np.log(np.maximum(power[:, fit], tiny)).T, 1)[0]
    entropy = np.array([_permutation_entropy(row) for row in x])
    corr = np.corrcoef(x)
    pairs = corr[np.triu_indices(len(x), 1)]
    eigen = np.linalg.eigvalsh(corr)[::-1]
    summaries = [pairs.mean(), pairs.std(), np.abs(pairs).mean(), *(eigen[:3] / eigen.sum())]
    blink = [np.log(max(np.ptp(x[index]), tiny)) for index in front]
    return np.concatenate([delta, gamma, slope, entropy, summaries, blink, [gamma[edge].mean()]])


def neurokit_rate(kind: str, x: np.ndarray, sfreq: float) -> float:
    """Beats or breaths per minute, found with NeuroKit2."""
    import neurokit2 as nk

    rate = int(sfreq)
    if kind == "heart":
        _, info = nk.ecg_peaks(nk.ecg_clean(x, sampling_rate=rate), sampling_rate=rate)
        peaks, low, high = info["ECG_R_Peaks"], 30, 220
    else:
        _, info = nk.rsp_peaks(nk.rsp_clean(x, sampling_rate=rate), sampling_rate=rate)
        peaks, low, high = info["RSP_Peaks"], 4, 60
    if len(peaks) < 3:
        raise ValueError("too few beats or breaths")
    value = 60.0 * sfreq / float(np.mean(np.diff(peaks)))
    if not low <= value <= high:
        raise ValueError("implausible heart or breathing rate")
    return value


def body_row(segment: np.ndarray, names: Sequence[str], sfreq: float,
             rate_fn: Callable = neurokit_rate) -> np.ndarray:
    """Heart rate, breathing rate, skin level and slope, and neck muscle activity."""
    rows = {name: segment[list(names).index(name)] for name in BODY_CHANNELS}
    if not all(np.isfinite(row).all() and np.ptp(row) > 0 for row in rows.values()):
        raise ValueError("body signal empty or flat")
    skin = rows["GSR"]  # raw device units: compared, never read as microsiemens
    per_minute = np.polyfit(np.arange(len(skin)) / sfreq / 60, skin, 1)[0]
    # Sample-to-sample change removes offsets and drift before measuring muscle activity.
    muscle = [np.log(max(np.diff(rows[name]).std(), np.finfo(float).tiny)) for name in MUSCLE_CHANNELS]
    return np.array([rate_fn("heart", rows["ECG"], sfreq), rate_fn("breath", rows["RESP"], sfreq),
                     skin.mean(), per_minute, *muscle])


def session_facts(piece: Piece) -> np.ndarray:
    return np.array([piece.sapo, piece.prompted, piece.minutes, piece.previous_rating,
                     piece.previous_rating == 0], dtype=np.float64)


def surface_laplacian(window: np.ndarray, names: Sequence[str], sfreq: float) -> np.ndarray:
    """The second reference: MNE's current source density on standard positions."""
    import mne

    raw = mne.io.RawArray(window * 1e-6, mne.create_info(list(names), sfreq, "eeg"), verbose="ERROR")
    raw.set_montage("standard_1005", verbose="ERROR")
    return mne.preprocessing.compute_current_source_density(raw, verbose="ERROR").get_data()


def process_eeg(window: np.ndarray, names: Sequence[str], sfreq: float,
                reference: str) -> tuple[np.ndarray, float]:
    """Re-reference, then filter 1-45 Hz and resample to 256 Hz using this piece alone."""
    from .report_epochs import process_window

    if reference == "average":
        window = window - window.mean(axis=0, keepdims=True)
    elif reference == "laplacian":
        window = surface_laplacian(window, names, sfreq)
    else:
        raise ValueError("reference must be average or laplacian")
    return process_window(window, sfreq, l_freq=1.0, h_freq=45.0, resample_hz=256.0)


# ── one recording ────────────────────────────────────────────────────────────

def build_recording(fetch: Callable[[int, int], bytes], channels: Sequence[Mapping[str, str]],
                    events: Sequence[Mapping[str, str]], *, participant: str, session: str,
                    fdt_size: int, eeg_names: Sequence[str],
                    references: Sequence[str] = ("average",), process_fn: Callable = process_eeg,
                    topology_fn: Callable = topology_features,
                    rate_fn: Callable = neurokit_rate) -> dict[str, tuple[dict, dict]]:
    """``{reference: (arrays, summary)}``. Every piece is read once and used by all."""
    names = [row["name"] for row in channels]
    absent = [name for name in (*eeg_names, *BODY_CHANNELS) if name not in names]
    if absent:
        raise ValueError(f"recording lacks channels {absent}")
    pieces, reasons = plan_pieces(events, participant=participant, session=session,
                                  n_samples=sample_count(len(names), fdt_size))
    eeg = [names.index(name) for name in eeg_names]
    rows = {reference: ([], [], []) for reference in references}
    labels, window_ids = [], []
    for piece in pieces:
        segment = read_samples(fetch, piece.body_start, piece.stop, len(names))
        window = segment[eeg, -(piece.stop - piece.start):]
        try:
            if not np.isfinite(window).all() or np.any(np.ptp(window, axis=1) <= 0):
                raise ValueError("EEG empty or flat")
            body_values = body_row(segment, names, SFREQ, rate_fn)
        except ValueError as exc:
            reasons[str(exc)] += 1
            continue
        for reference, (ordinary, body, topology) in rows.items():
            clean, rate = process_fn(window, eeg_names, float(SFREQ), reference)
            ordinary.append(np.concatenate([ordinary_features(clean[None], rate)[0],
                                            extra_eeg_features(clean, eeg_names, rate)]))
            body.append(np.concatenate([body_values, session_facts(piece)]))
            topology.append(topology_fn(clean[None])[0])
        labels.append(piece.label)
        window_ids.append(piece.window_id)
    out = {}
    for reference, (ordinary, body, topology) in rows.items():
        arrays = {"ordinary": np.asarray(ordinary), "body": np.asarray(body),
                  "topology": np.asarray(topology), "labels": np.asarray(labels, dtype=np.int64),
                  "participants": np.asarray([participant] * len(labels), dtype=str),
                  "window_ids": np.asarray(window_ids, dtype=str)}
        summary = {"participant": participant, "session": session, "reference": reference,
                   "pieces": len(labels), "left_out": dict(sorted(reasons.items()))}
        out[reference] = (arrays, summary)
    return out


# ── the lock ─────────────────────────────────────────────────────────────────

def require_lock(path: str | Path) -> dict:
    """The lock a person wrote after signing off, or an error before any network call.

    ``protocol`` is the preregistration document, relative to the lock file.
    ``recordings`` lists participant, session, ``fdt_size``, ``channels_sha256``
    and ``events_sha256``; ``eeg_channels`` is fixed from the channel tables.
    """
    path = Path(path)
    lock = json.loads(path.read_text(encoding="utf-8"))
    if lock.get("locked") is not True:
        raise PermissionError("the preregistration is not locked")
    if (lock.get("dataset_id"), lock.get("dataset_version")) != (DATASET_ID, DATASET_VERSION):
        raise PermissionError("the lock is for another dataset or version")
    digest = hashlib.sha256((path.parent / lock["protocol"]).read_bytes()).hexdigest()
    if digest != lock.get("protocol_sha256"):
        raise PermissionError("the preregistration document changed after it was locked")
    if not lock.get("recordings") or not lock.get("eeg_channels"):
        raise PermissionError("the lock must list the recordings and the EEG channels")
    return lock


def _locked_table(fetch_small: Callable[[str], bytes], url: str, digest: str) -> list[dict]:
    data = fetch_small(url)
    if hashlib.sha256(data).hexdigest() != digest:
        raise ValueError(f"file changed since the lock: {url.rsplit('/', 1)[-1]}")
    return read_tsv(data.decode("utf-8-sig"))


def build(lock_path: str | Path, out_dir: str | Path, *, reader=None,
          fetch_small: Callable[[str], bytes] | None = None,
          allow_network: bool = False, **options) -> dict:
    """Both references for every locked recording. A finished recording is never redone.

    ``reader`` and ``fetch_small`` default to the repository's approved chunk
    reader and capped sidecar fetch, which run only when ``allow_network=True``.
    """
    lock = require_lock(lock_path)
    out_dir = Path(out_dir)
    if reader is None or fetch_small is None:
        if allow_network is not True:
            raise PermissionError("network access to OpenNeuro is not approved for this run")
        from pipelines.openneuro_chunked import (ApprovedChunkReader, fetch_small_object,
                                                 license_state_from_description)
        from tools.data_access.approved_adapter import ApprovedAcquisitionAdapter

        fetch_small = fetch_small or partial(fetch_small_object, allow_network=allow_network)
        if reader is None:
            licence = license_state_from_description(
                fetch_small(f"{BUCKET_URL}/{DATASET_ID}/dataset_description.json").decode("utf-8-sig"))
            reader = ApprovedChunkReader(
                ApprovedAcquisitionAdapter(out_dir / "chunk-cache"), dataset_id=DATASET_ID,
                base_url=BUCKET_URL, allow_network=allow_network, license_state=licence)
    references = ("average", "laplacian")
    summaries = []
    lock_digest = hashlib.sha256(Path(lock_path).read_bytes()).hexdigest()
    inventory = {"version": 1, "lock_sha256": lock_digest, "references": list(references), "files": {}}
    stems = [f"{r['participant']}_{r['session']}_task-meditation" for r in lock["recordings"]]
    if len(set(stems)) != len(stems):
        raise ValueError("duplicate locked recording")
    for recording in lock["recordings"]:
        person, session = recording["participant"], recording["session"]
        stem = f"{person}_{session}_task-meditation"
        key = f"{person}/{session}/eeg/{stem}"
        done = {reference: out_dir / reference / f"{stem}.npz" for reference in references}
        if any(path.exists() for path in done.values()):
            if not all(path.exists() for path in done.values()):
                raise ValueError("incomplete reference pair; use a fresh output directory")
            for reference, path in done.items():
                summary = json.loads(path.with_suffix(".json").read_text(encoding="utf-8"))
                if (summary.get("lock_sha256") != lock_digest or summary.get("reference") != reference
                        or summary.get("participant") != person or summary.get("session") != session
                        or summary.get("features_sha256") != _file_digest(path)):
                    raise ValueError("existing output does not match locked recording")
                inventory["files"][f"{reference}/{path.name}"] = summary["features_sha256"]
            continue
        folder = f"{BUCKET_URL}/{DATASET_ID}/{key}"
        channels = _locked_table(fetch_small, f"{folder}_channels.tsv", recording["channels_sha256"])
        events = _locked_table(fetch_small, f"{folder}_events.tsv", recording["events_sha256"])
        chunk, received = itertools.count(), hashlib.sha256()

        def fetch(offset, length, key=f"{key}_eeg.fdt", size=recording["fdt_size"]):
            # The approved reader evicts each cached range as soon as it is read. The
            # server publishes no checksum for a range, so record one of what arrived.
            data = reader.read_range(key=key, expected_size=size, start_byte=offset,
                                     end_byte=offset + length - 1, chunk_index=next(chunk))
            received.update(data)
            return data

        built = build_recording(fetch, channels, events, participant=person, session=session,
                                fdt_size=recording["fdt_size"], eeg_names=lock["eeg_channels"],
                                references=references, **options)
        for reference, (arrays, summary) in built.items():
            target = done[reference]
            summary["ranges_sha256"] = received.hexdigest()
            target.parent.mkdir(parents=True, exist_ok=True)
            summary["lock_sha256"] = lock_digest
            unfinished = target.with_suffix(".part")
            with unfinished.open("wb") as handle:
                np.savez(handle, **arrays)
            os.replace(unfinished, target)
            summary["features_sha256"] = _file_digest(target)
            target.with_suffix(".json").write_text(json.dumps(summary, sort_keys=True), encoding="utf-8")
            inventory["files"][f"{reference}/{target.name}"] = summary["features_sha256"]
            summaries.append(summary)
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / "inventory.json").write_text(json.dumps(inventory, sort_keys=True), encoding="utf-8")
    return {"recordings_built": len(summaries) // len(references), "summaries": summaries}


def _file_digest(path: Path) -> str:
    with path.open("rb") as handle:
        return hashlib.file_digest(handle, "sha256").hexdigest()


def load_features(folder: str | Path, *, reference: str | None = None) -> dict[str, np.ndarray]:
    """Load one complete reference from a build inventory."""
    folder = Path(folder)
    reference = reference or folder.name
    if reference not in ("average", "laplacian") or folder.name != reference:
        raise ValueError("explicit matching reference directory required")
    inventory = json.loads((folder.parent / "inventory.json").read_text(encoding="utf-8"))
    if inventory.get("version") != 1 or inventory.get("references") != ["average", "laplacian"]:
        raise ValueError("invalid reference inventory")
    files = inventory["files"]
    expected = {key.removeprefix(reference + "/"): value for key, value in files.items()
                if key.startswith(reference + "/")}
    other = "laplacian" if reference == "average" else "average"
    other_names = {key.removeprefix(other + "/") for key in files if key.startswith(other + "/")}
    actual = {path.name for path in folder.glob("*.npz")}
    if not expected or actual != set(expected) or set(expected) != other_names:
        raise ValueError("missing or extra recording files in reference inventory")
    parts = []
    for name in sorted(expected):
        if Path(name).name != name:
            raise ValueError("invalid recording filename")
        path = folder / name
        summary = json.loads(path.with_suffix(".json").read_text(encoding="utf-8"))
        if (summary.get("reference") != reference
                or summary.get("lock_sha256") != inventory.get("lock_sha256")
                or summary.get("features_sha256") != expected[name]
                or _file_digest(path) != expected[name]):
            raise ValueError("recording reference or digest mismatch")
        with np.load(path, allow_pickle=False) as data:
            part = {key: data[key] for key in data.files}
        if len(part["labels"]):
            _roster(part)
            parts.append(part)
    if not parts:
        raise ValueError("no feature files with pieces in them")
    combined = {key: np.concatenate([part[key] for part in parts]) for key in parts[0]}
    _roster(combined)
    return combined


def held_out_probabilities(features, labels, participants) -> np.ndarray:
    """Each piece's chance of "deeper" from a model that never saw that person."""
    from sklearn.linear_model import LogisticRegression
    from sklearn.pipeline import make_pipeline
    from sklearn.preprocessing import StandardScaler

    probability = np.zeros(len(labels))
    for person in np.unique(participants):
        test = participants == person
        model = make_pipeline(StandardScaler(), LogisticRegression(max_iter=2000))
        model.fit(features[~test], labels[~test])
        probability[test] = model.predict_proba(features[test])[:, 1]
    return probability


def auc(labels, scores) -> float:
    """Chance that a deeper piece outscores a shallower one; ties count half."""
    labels, scores = np.asarray(labels), np.asarray(scores, dtype=np.float64)
    high, low = scores[labels == 1], scores[labels == 0]
    if not len(high) or not len(low):
        raise ValueError("both classes are needed")
    difference = high[:, None] - low[None, :]
    return float((np.sum(difference > 0) + 0.5 * np.sum(difference == 0)) / difference.size)


def auc_gain(before, after, labels, participants, *, draws: int = 10000, seed: int = 0) -> dict:
    """Mean within-person AUC gain, with a 95% range from resampling people."""
    gains = []
    for person in np.unique(participants):
        rows = participants == person
        if len(np.unique(labels[rows])) == 2:
            gains.append(auc(labels[rows], after[rows]) - auc(labels[rows], before[rows]))
    if len(gains) < 2:
        raise ValueError("at least two people with both classes are needed")
    gains = np.asarray(gains)
    picks = np.random.default_rng(seed).integers(0, len(gains), size=(draws, len(gains)))
    low, high = np.quantile(gains[picks].mean(axis=1), (0.025, 0.975))
    return {"mean": float(gains.mean()), "low": float(low), "high": float(high), "people": len(gains)}


def _roster(data: Mapping[str, np.ndarray]) -> str:
    """Identity of retained windows and labels, independent of row order.

    This checks declared row identities, not feature authenticity or preprocessing.
    """
    required = ("ordinary", "body", "topology", "labels", "participants", "window_ids")
    if any(key not in data for key in required):
        raise ValueError("missing post-QC window identities or feature fields")
    labels, people, ids = (np.asarray(data[key]) for key in ("labels", "participants", "window_ids"))
    if (labels.ndim != 1 or people.shape != labels.shape or ids.shape != labels.shape
            or not len(labels) or any(np.asarray(data[k]).ndim != 2
                or len(data[k]) != len(labels) for k in ("ordinary", "body", "topology"))
            or not np.isin(labels, [0, 1]).all()):
        raise ValueError("invalid post-QC row dimensions or labels")
    for key in ("ordinary", "body", "topology"):
        value = data[key]
        if np.ma.isMaskedArray(value) or not np.issubdtype(np.asarray(value).dtype, np.number):
            raise ValueError("masked or nonnumeric feature array")
        if not np.isfinite(value).all():
            raise ValueError("nonfinite feature array")
    keys = ids.tolist()
    if (any(type(k) is not str or len(k) != 64 or
            any(c not in "0123456789abcdef" for c in k) for k in keys)
            or len(set(keys)) != len(keys)):
        raise ValueError("invalid or duplicate post-QC window identities")
    if any(type(p) is not str or not p for p in people.tolist()):
        raise ValueError("invalid participant identities")
    rows = sorted(zip(keys, people.tolist(), labels.astype(int).tolist()))
    return hashlib.sha256(json.dumps(rows, separators=(",", ":")).encode()).hexdigest()


def _body_digest(data: Mapping[str, np.ndarray]) -> str:
    _roster(data)
    order = np.argsort(data["window_ids"])
    body = np.ascontiguousarray(np.asarray(data["body"], dtype="<f8")[order])
    digest = hashlib.sha256(json.dumps(body.shape).encode("ascii"))
    digest.update(body.tobytes())
    return digest.hexdigest()


def score(data: Mapping[str, np.ndarray], *, evaluate_fn: Callable = evaluate,
          probability_fn: Callable = held_out_probabilities) -> dict:
    """Pass marks 1 to 3 on one reference."""
    roster = _roster(data)
    ordinary, body, topology = data["ordinary"], data["body"], data["topology"]
    labels, people = data["labels"], data["participants"]
    result = evaluate_fn(ordinary, body, topology, labels, people)
    without = np.column_stack([ordinary, body])
    result["auc_gain"] = auc_gain(probability_fn(without, labels, people),
                                  probability_fn(np.column_stack([without, topology]), labels, people),
                                  labels, people)
    # The current evaluator abstains from inference for overlapping LOSO folds.
    # Keep that verdict intact; these marks describe fitted-model diagnostics only.
    result["diagnostic_marks_met"] = bool(result.get("evidence_class") == "DIAGNOSTIC_FLOAT_ONLY"
                            and result["verdict"] == "ABSTAIN"
                            and result["gain"] > 0
                            and result["gain"] > result["shuffled_topology_gain"]
                            and result["auc_gain"]["mean"] >= MIN_AUC_GAIN
                            and result["auc_gain"]["low"] > 0)
    result["passes"] = False
    result["window_roster_sha256"] = roster
    result["body_roster_sha256"] = _body_digest(data)
    result["scientific_pass"] = False
    return result


def pass_mark(average: Mapping, laplacian: Mapping) -> dict:
    """Mark 4: the gain has to hold under the second reference as well."""
    if (not average.get("window_roster_sha256")
            or average["window_roster_sha256"] != laplacian.get("window_roster_sha256")):
        raise ValueError("reference post-QC window rosters differ or are missing")
    if (not average.get("body_roster_sha256")
            or average["body_roster_sha256"] != laplacian.get("body_roster_sha256")):
        raise ValueError("reference body features differ or are missing")
    return {"topology_adds_value": False, "verdict": "ABSTAIN",
            "diagnostic_marks_met": bool(average.get("diagnostic_marks_met") is True
                                         and laplacian.get("diagnostic_marks_met") is True),
            "average": dict(average), "laplacian": dict(laplacian), "scientific_pass": False}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    commands = parser.add_subparsers(dest="command", required=True)
    one = commands.add_parser("build")
    one.add_argument("--lock", required=True)
    one.add_argument("--out", required=True)
    one.add_argument("--allow-network", action="store_true",
                     help="approve the bounded OpenNeuro reads for this run")
    two = commands.add_parser("score")
    two.add_argument("--features", required=True, help="the average-reference folder")
    two.add_argument("--second", required=True, help="the Laplacian folder")
    args = parser.parse_args(argv)
    if args.command == "build":
        report = build(args.lock, args.out, allow_network=args.allow_network)
    else:
        first, second = Path(args.features), Path(args.second)
        if first.resolve().parent != second.resolve().parent:
            raise ValueError("reference folders must belong to the same build inventory")
        report = pass_mark(score(load_features(first, reference="average")),
                           score(load_features(second, reference="laplacian")))
    print(json.dumps(report, indent=2, sort_keys=True, allow_nan=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
