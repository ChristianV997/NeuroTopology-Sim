"""Optional conservative identity guard for participant-time split declarations.

Reject ambiguous spellings rather than silently merging distinct participants.
This checks declared IDs, not real-world identity or source authenticity.
"""
from __future__ import annotations

import unicodedata

from .participant_time_split import _bounds, _labels, _vector, validate_participant_time_split


def validate_identity_guard(plan, subjects, sessions, timestamps, **kwargs):
    """Validate a split after rejecting case/width aliases in participant IDs.

    Integer IDs remain integers. A source-specific identity registry is needed
    to establish whether differently spelled IDs denote the same person.
    """
    subjects = _labels(subjects, "subjects")
    spellings = {}
    for value in subjects:
        key = (str, " ".join(unicodedata.normalize("NFKC", unicodedata.normalize(
            "NFKC", value).casefold()).split())) if isinstance(value, str) else (int, value)
        if not key[1]:
            raise ValueError("empty normalized participant ID")
        previous = spellings.setdefault(key, value)
        if previous != value:
            raise ValueError("ambiguous participant ID aliases")
    validate_participant_time_split(plan, subjects, sessions, timestamps, **kwargs)


def validate_target_clock(timestamps, target_starts, target_ends, prediction_horizon):
    """Check declared target support is strictly future and inside the horizon.

    A target interval may start at the decision time, but must end later.
    These declarations cannot establish how the labels were actually computed.
    """
    times = _vector(timestamps, "timestamps")
    starts = _vector(target_starts, "target_starts", len(times))
    ends = _vector(target_ends, "target_ends", len(times))
    from .participant_time_split import _scalar

    horizon = _scalar(prediction_horizon, "prediction_horizon", nonnegative=True)
    if horizon <= 0:
        raise ValueError("positive prediction horizon required")
    _, latest = _bounds(times, times * 0, horizon, 0.)
    if ((starts < times).any() or (ends < starts).any() or
            (ends <= times).any() or (ends > latest).any()):
        raise ValueError("target support must be future and within prediction horizon")


def run_identity_guarded_benchmark(dataset, *, split_plan, target_starts, target_ends,
                                   embargo=0.0, **kwargs):
    """Run the opt-in benchmark only after independent declared-ID validation.

    Invalid identity declarations raise ValueError before fitting. Callers must
    supply an authoritative mapping for aliases not detectable by normalization.
    """
    from .benchmark import run_benchmark

    if split_plan is None or "window_length" not in dataset.controls:
        raise ValueError("split plan and window_length required")
    validate_identity_guard(
        split_plan, dataset.subjects, dataset.sessions, dataset.timestamps,
        window_lengths=dataset.controls["window_length"],
        prediction_horizon=dataset.prediction_horizon, embargo=embargo,
    )
    validate_target_clock(dataset.timestamps, target_starts, target_ends, dataset.prediction_horizon)
    return run_benchmark(dataset, split_plan=split_plan, embargo=embargo, **kwargs)
