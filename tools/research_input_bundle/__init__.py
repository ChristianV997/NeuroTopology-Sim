"""Declared, in-memory precomputed window bundle; no raw-data access."""
from dataclasses import dataclass
from types import MappingProxyType
import numpy as np


@dataclass(frozen=True)
class Bundle:
    X: np.ndarray
    y: np.ndarray
    participant_ids: tuple
    channel_ids: tuple
    reference: str
    units: str
    sfreq: float
    dataset_id: str
    windows: tuple

    def manifest(self):
        """Immutable declared window bindings, in runner row order."""
        return self.windows

    def runner_args(self):
        return ((self.X, self.y, self.participant_ids),
                dict(channel_ids=self.channel_ids, reference=self.reference,
                     units=self.units, sfreq=self.sfreq, dataset_id=self.dataset_id))


def _names(values, n):
    if isinstance(values, str) or np.ma.isMaskedArray(values):
        raise ValueError("unmasked identifier sequence required")
    values = tuple(values)
    if len(values) != n or any(type(x) is not str or not x or x != x.strip()
                                for x in values):
        raise ValueError("canonical nonempty identifiers required")
    return values


def build_bundle(X, y, participant_ids, *, channel_ids, reference, units,
                 sfreq, dataset_id, windows, valid):
    """Validate aligned declarations; reject invalid rows rather than silently drop."""
    if any(np.ma.isMaskedArray(v) for v in (X, y, valid)):
        raise ValueError("masked inputs require explicit validity")
    X, y, valid = np.asarray(X), np.asarray(y), np.asarray(valid)
    if (X.ndim != 3 or min(X.shape) < 2 or X.dtype.kind not in "fiu"
            or not np.isfinite(X).all()):
        raise ValueError("finite epoch x channel x sample array required")
    n, c, _ = X.shape
    if valid.shape != (n,) or valid.dtype.kind != "b" or not valid.all():
        raise ValueError("all supplied windows must be explicitly valid")
    if y.shape != (n,) or y.dtype.kind not in "iu" or len(set(y.tolist())) < 2:
        raise ValueError("integer class labels required")
    people = _names(participant_ids, n)
    channels = _names(channel_ids, c)
    if len(set(channels)) != c:
        raise ValueError("duplicate channels")
    _names((reference, units, dataset_id), 3)
    if isinstance(sfreq, bool) or not np.isfinite(sfreq) or sfreq <= 0:
        raise ValueError("positive finite sampling frequency required")
    windows = tuple(windows)
    if len(windows) != n:
        raise ValueError("one clock binding per epoch required")
    keys, owners, bindings = set(), {}, []
    for participant, w in zip(people, windows):
        if not isinstance(w, dict):
            raise ValueError("window binding required")
        clock, recording = _names((w.get("clock"), w.get("recording")), 2)
        start, stop = w.get("start"), w.get("stop")
        if type(start) is not int or type(stop) is not int or start < 0 or stop-start != X.shape[2]:
            raise ValueError("invalid half-open sample interval")
        if recording in owners and owners[recording] != participant:
            raise ValueError("recording assigned to multiple participants")
        owners[recording] = participant
        key = (recording, clock, start, stop)
        if key in keys:
            raise ValueError("duplicate window")
        keys.add(key)
        bindings.append(MappingProxyType(dict(participant=participant, recording=recording,
                                              clock=clock, start=start, stop=stop, valid=True)))
    # Immutable bytes backing prevents callers from re-enabling writes.
    X = np.frombuffer(X.tobytes(), dtype=X.dtype).reshape(X.shape)
    y = np.frombuffer(y.tobytes(), dtype=y.dtype).reshape(y.shape)
    return Bundle(X, y, people, channels, reference, units,
                  float(sfreq), dataset_id, tuple(bindings))
