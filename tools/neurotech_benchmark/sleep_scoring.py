"""Descriptive sleep-stage agreement against independent, aligned annotations.

No alignment, staging or label inference is performed. Epoch keys identify
the same recording and native sample interval on both sides. Results are not clinical
validation and cannot establish consciousness or meditative state.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Sequence

import numpy as np

STAGES = ("WAKE", "N1", "N2", "N3", "REM")


@dataclass(frozen=True)
class SleepEpoch:
    recording_id: str
    start_sample: int
    sfreq_hz: int

    def __post_init__(self):
        if (type(self.recording_id) is not str or not self.recording_id
                or self.recording_id != self.recording_id.strip()
                or type(self.start_sample) is not int or self.start_sample < 0
                or type(self.sfreq_hz) is not int or self.sfreq_hz <= 0):
            raise ValueError("canonical recording, sample onset and integer sampling rate required")


@dataclass(frozen=True)
class SleepAgreement:
    reference_source_id: str
    prediction_source_id: str
    epochs: tuple[SleepEpoch, ...]
    stages: tuple[str, ...]
    confusion_reference_rows: tuple[tuple[int, ...], ...]
    support: tuple[int, ...]
    recall: tuple[float | None, ...]
    accuracy: float
    balanced_accuracy_present: float
    cohen_kappa: float | None
    n_epochs: int
    scientific_pass: bool = False


def _strings(values: Sequence[str], name: str) -> tuple[str, ...]:
    if isinstance(values, (str, bytes)) or np.ma.isMaskedArray(values):
        raise ValueError(f"{name} must be an unmasked sequence")
    try:
        result = tuple(values)
    except TypeError as exc:
        raise ValueError(f"{name} must be a sequence") from exc
    if not result or any(not isinstance(v, str) or not v or v != v.strip() for v in result):
        raise ValueError(f"canonical nonempty {name} required")
    return tuple(str(v) for v in result)


def score_sleep_stages(reference, prediction, *, reference_epoch_ids, prediction_epoch_ids,
                       reference_source_id: str, prediction_source_id: str) -> SleepAgreement:
    """Score exactly aligned 30-second epochs with explicitly mapped labels.

    Unknown/unscored stages must be handled by the caller with a documented
    exclusion mask before scoring. Missing reference classes have undefined
    recall; balanced accuracy averages only classes present in the reference.
    Kappa is undefined when chance agreement is one.
    """
    if (any(type(v) is not str or not v or v != v.strip()
            for v in (reference_source_id, prediction_source_id))
            or reference_source_id == prediction_source_id or reference is prediction):
        raise ValueError("distinct declared reference and prediction sources required")
    truth = _strings(reference, "reference stages")
    pred = _strings(prediction, "predicted stages")
    def epochs(values):
        if isinstance(values, (str, bytes)) or np.ma.isMaskedArray(values):
            raise ValueError("unmasked sleep epoch keys required")
        try:
            keys = tuple(values)
        except TypeError as exc:
            raise ValueError("sleep epoch keys required") from exc
        if any(type(key) is not SleepEpoch for key in keys):
            raise ValueError("structured sleep epoch keys required")
        return keys

    ids, pred_ids = epochs(reference_epoch_ids), epochs(prediction_epoch_ids)
    if len(truth) != len(pred) or len(ids) != len(truth) or ids != pred_ids or len(set(ids)) != len(ids):
        raise ValueError("unique aligned epoch IDs and equal lengths required")
    clocks = {}
    for key in sorted(ids, key=lambda k: (k.recording_id, k.start_sample)):
        rate, end = clocks.get(key.recording_id, (key.sfreq_hz, 0))
        if rate != key.sfreq_hz or key.start_sample < end:
            raise ValueError("inconsistent recording clock or overlapping epochs")
        clocks[key.recording_id] = (rate, key.start_sample + 30 * rate)
    if not set(truth).issubset(STAGES) or not set(pred).issubset(STAGES):
        raise ValueError("explicit canonical sleep-stage labels required")
    lookup = {stage: i for i, stage in enumerate(STAGES)}
    counts = np.zeros((len(STAGES), len(STAGES)), dtype=np.int64)
    np.add.at(counts, ([lookup[s] for s in truth], [lookup[s] for s in pred]), 1)
    support = counts.sum(axis=1)
    recall = tuple(float(counts[i, i] / n) if n else None for i, n in enumerate(support))
    n = len(truth)
    correct = int(np.trace(counts))
    # Integer numerator avoids rounding the chance-agreement denominator to zero.
    chance_numerator = sum(int(a) * int(b) for a, b in zip(support, counts.sum(axis=0)))
    denominator = n * n - chance_numerator
    kappa = None if denominator == 0 else (correct * n - chance_numerator) / denominator
    return SleepAgreement(reference_source_id, prediction_source_id, ids, STAGES,
                          tuple(tuple(int(v) for v in row) for row in counts),
                          tuple(int(v) for v in support), recall,
                          correct / n, sum(v for v in recall if v is not None) / int((support > 0).sum()),
                          kappa, n)
