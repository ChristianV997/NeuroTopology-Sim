"""Local sidecar for jointly participant-disjoint and forward-time splits.

The benchmark can consume this plan explicitly via its opt-in split_plan path.
Labels, features and outcomes are never inspected. Source identity,
timestamps, feature-window lengths and the target horizon are caller supplied.
Timestamps must share a comparable clock across all participants.

Rows represent a decision at timestamp t, a feature window [t - length, t],
and a target ending at t + horizon. Boundaries allow touching intervals after
the embargo. Rows outside their assigned subject/time band are excluded;
eligible rows removed for temporal overlap are recorded separately as purged.
"""
from __future__ import annotations

from dataclasses import dataclass
import hashlib
from itertools import islice
import json
from math import isfinite
from numbers import Integral, Real

import numpy as np

from .splits import LockedSplit, validate_split

MAX_ROWS = 100_000
Subject = str | int


@dataclass(frozen=True)
class ParticipantTimeSplit:
    """A forward-time LockedSplit plus the independent participant partition."""

    locked: LockedSplit
    validation_cutoff: float
    train_subjects: tuple[Subject, ...]
    validation_subjects: tuple[Subject, ...]
    test_subjects: tuple[Subject, ...]
    excluded: tuple[int, ...]
    metadata_checksum: str = ""


def _scalar(value, name, *, nonnegative=False):
    if isinstance(value, (bool, np.bool_)) or not isinstance(value, Real):
        raise ValueError(f"{name} must be numeric, not boolean")
    try:
        result = float(value)
    except (OverflowError, ValueError) as exc:
        raise ValueError(f"{name} must be finite") from exc
    if not isfinite(result) or (nonnegative and result < 0):
        raise ValueError(f"{name} must be finite" + (" and nonnegative" if nonnegative else ""))
    return result


def _labels(values, name):
    if isinstance(values, (str, bytes)):
        raise ValueError(f"{name} must be a vector of IDs")
    try:
        items = tuple(islice(iter(values), MAX_ROWS + 1))
    except TypeError as exc:
        raise ValueError(f"{name} must be a vector of IDs") from exc
    if not items or len(items) > MAX_ROWS:
        raise ValueError(f"{name} must be nonempty and within the row limit")
    result = []
    for value in items:
        if isinstance(value, str) and value and value == value.strip():
            result.append(str(value))
        elif isinstance(value, Integral) and not isinstance(value, (bool, np.bool_)):
            result.append(int(value))
        else:
            raise ValueError(f"{name} requires canonical string or integer IDs")
    if len({type(v) for v in result}) != 1:
        raise ValueError(f"{name} cannot mix string and integer IDs")
    return tuple(result)


def _vector(values, name, n=None):
    try:
        items = tuple(islice(iter(values), MAX_ROWS + 1))
    except TypeError as exc:
        raise ValueError(f"{name} must be a vector") from exc
    if not items or len(items) > MAX_ROWS or (n is not None and len(items) != n):
        raise ValueError(f"{name} must be a bounded row-aligned vector")
    return np.array([_scalar(v, name) for v in items], dtype=float)


def _metadata(subjects, sessions, timestamps, window_lengths):
    subjects = _labels(subjects, "subjects")
    sessions = _labels(sessions, "sessions")
    n = len(subjects)
    if n < 3 or len(sessions) != n:
        raise ValueError("at least three aligned subject/session rows required")
    times = _vector(timestamps, "timestamps", n)
    if isinstance(window_lengths, Real) or isinstance(window_lengths, np.bool_):
        windows = np.full(n, _scalar(window_lengths, "window_lengths", nonnegative=True))
    else:
        windows = _vector(window_lengths, "window_lengths", n)
        if np.any(windows < 0):
            raise ValueError("window_lengths must be nonnegative")
    return subjects, sessions, times, windows


def _partition(subjects, train_subjects, validation_subjects, test_subjects):
    groups = tuple(_labels(g, name) for g, name in (
        (train_subjects, "train_subjects"), (validation_subjects, "validation_subjects"),
        (test_subjects, "test_subjects")))
    sets = tuple(set(g) for g in groups)
    if any(len(g) != len(s) for g, s in zip(groups, sets)):
        raise ValueError("duplicate participant in partition")
    if any(sets[i] & sets[j] for i in range(3) for j in range(i + 1, 3)):
        raise ValueError("participant partition must be disjoint")
    if set.union(*sets) != set(subjects):
        raise ValueError("participant partition must cover exactly the observed subjects")
    return groups, sets


def _eligible(subjects, times, groups, validation_cutoff, test_cutoff):
    return tuple(np.array([s in group for s in subjects]) & time_mask
                 for group, time_mask in zip(groups, (
                     times < validation_cutoff,
                     (times >= validation_cutoff) & (times < test_cutoff),
                     times >= test_cutoff)))


def _bounds(times, windows, horizon, embargo):
    try:
        with np.errstate(over="raise", invalid="raise"):
            starts = times - windows
            targets = times + horizon
            ends = targets + embargo
    except FloatingPointError as exc:
        raise ValueError("non-finite time boundary arithmetic") from exc
    if (np.any((windows > 0) & (starts >= times))
            or np.any((horizon > 0) & (targets <= times))
            or np.any((embargo > 0) & (ends <= targets))):
        raise ValueError("time precision cannot represent the declared window, horizon or embargo")
    return starts, ends


def _indices(mask):
    return tuple(int(i) for i in np.flatnonzero(mask))


def _metadata_checksum(subjects, sessions, times, windows):
    """Bind row order, identities, times and lookbacks without using outcomes."""
    digest = hashlib.sha256(b"participant-time-metadata-v1\0")
    digest.update(json.dumps([subjects, sessions], ensure_ascii=True, separators=(",", ":")).encode("ascii"))
    digest.update(b"\0")
    for values in (times, windows):
        digest.update(np.asarray(values, dtype="<f8").tobytes())
    return digest.hexdigest()


def locked_participant_time_split(subjects, sessions, timestamps, *, train_subjects,
                                  validation_subjects, test_subjects, validation_cutoff,
                                  test_cutoff, prediction_horizon, window_lengths,
                                  embargo=0.0) -> ParticipantTimeSplit:
    """Build a three-way split with explicit subject sets and time cutoffs.

    Train uses only its subjects before validation_cutoff; validation uses its
    subjects in [validation_cutoff, test_cutoff); test uses its subjects at or
    after test_cutoff. Purge earlier rows whose target plus embargo overlaps a
    later feature window. All three partitions must remain nonempty.
    """
    subjects, sessions, times, windows = _metadata(subjects, sessions, timestamps, window_lengths)
    groups, sets = _partition(subjects, train_subjects, validation_subjects, test_subjects)
    vc = _scalar(validation_cutoff, "validation_cutoff")
    tc = _scalar(test_cutoff, "test_cutoff")
    horizon = _scalar(prediction_horizon, "prediction_horizon", nonnegative=True)
    gap = _scalar(embargo, "embargo", nonnegative=True)
    if vc >= tc or horizon <= 0:
        raise ValueError("ordered cutoffs and positive prediction horizon required")
    starts, ends = _bounds(times, windows, horizon, gap)
    tr, va, te = _eligible(subjects, times, sets, vc, tc)
    if not all(np.any(m) for m in (tr, va, te)):
        raise ValueError("each participant/time band must contain rows")
    # First protect the outer test boundary, then the inner validation boundary.
    clean_va = va & (ends <= min(tc, float(np.min(starts[te]))))
    if not np.any(clean_va):
        raise ValueError("temporal purging consumed validation")
    inner_limit = min(vc, float(np.min(starts[clean_va])), float(np.min(starts[te])))
    clean_tr = tr & (ends <= inner_limit)
    if not np.any(clean_tr):
        raise ValueError("temporal purging consumed training")
    eligible = tr | va | te
    retained = clean_tr | clean_va | te
    locked = LockedSplit("forward-time", _indices(clean_tr), _indices(clean_va), _indices(te),
                         cutoff=tc, purged=_indices(eligible & ~retained),
                         prediction_horizon=horizon, embargo=gap)
    plan = ParticipantTimeSplit(locked, vc, *groups, _indices(~eligible),
                                _metadata_checksum(subjects, sessions, times, windows))
    validate_participant_time_split(plan, subjects, sessions, times, window_lengths=windows,
                                    prediction_horizon=horizon, embargo=gap)
    return plan


def validate_participant_time_split(plan, subjects, sessions, timestamps, *, window_lengths,
                                    prediction_horizon, embargo=0.0) -> None:
    """Fail closed on malformed plans, participant leakage, and temporal overlap.

    Supply the actual horizon, embargo and windows independently of the plan.
    This validates declarations, not source authenticity.
    """
    if not isinstance(plan, ParticipantTimeSplit) or not isinstance(plan.locked, LockedSplit):
        raise ValueError("participant-time plan required")
    split = plan.locked
    if split.strategy != "forward-time" or split.locked is not True:
        raise ValueError("a locked forward-time split is required")
    subjects, sessions, times, windows = _metadata(subjects, sessions, timestamps, window_lengths)
    if plan.metadata_checksum != _metadata_checksum(subjects, sessions, times, windows):
        raise ValueError("split metadata checksum differs from supplied row identities, times or windows")
    _, groups = _partition(subjects, plan.train_subjects, plan.validation_subjects, plan.test_subjects)
    vc = _scalar(plan.validation_cutoff, "validation_cutoff")
    tc = _scalar(split.cutoff, "test_cutoff")
    horizon = _scalar(prediction_horizon, "prediction_horizon", nonnegative=True)
    gap = _scalar(embargo, "embargo", nonnegative=True)
    if (horizon != _scalar(split.prediction_horizon, "locked prediction_horizon", nonnegative=True)
            or gap != _scalar(split.embargo, "locked embargo", nonnegative=True)):
        raise ValueError("locked horizon or embargo differs from supplied metadata")
    if vc >= tc or horizon <= 0:
        raise ValueError("ordered cutoffs and positive prediction horizon required")
    starts, ends = _bounds(times, windows, horizon, gap)
    n = len(subjects)
    parts = (split.train, split.validation, split.test, split.purged, plan.excluded)
    seen = set()
    for part in parts:
        if not isinstance(part, tuple) or len(part) > n:
            raise ValueError("split indices must be tuples")
        for index in part:
            if (isinstance(index, (bool, np.bool_)) or not isinstance(index, Integral)
                    or not 0 <= index < n or index in seen):
                raise ValueError("duplicate, invalid or overlapping split indices")
            seen.add(index)
    if len(seen) != n or not all(parts[:3]):
        raise ValueError("all rows must be accounted for and all three splits nonempty")
    eligible = _eligible(subjects, times, groups, vc, tc)
    if set(plan.excluded) != set(_indices(~(eligible[0] | eligible[1] | eligible[2]))):
        raise ValueError("excluded indices do not match participant/time eligibility")
    if any(not eligible[i][list(part)].all() for i, part in enumerate(parts[:3])):
        raise ValueError("split violates participant/time assignment")
    train, validation, test = (list(part) for part in parts[:3])
    if (np.any(ends[train] > vc) or np.any(ends[validation] > tc)):
        raise ValueError("target horizon or embargo crosses a declared cutoff")
    # Reuse the benchmark's horizon/window/embargo checks on all boundaries.
    validate_split(split, np.asarray(subjects), np.asarray(sessions), times,
                   prediction_horizon=horizon, window_lengths=windows, embargo=gap)
