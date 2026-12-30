"""Optional conservative identity guard for participant-time split declarations.

Reject ambiguous spellings rather than silently merging distinct participants.
This checks declared IDs, not real-world identity or source authenticity.
"""
from __future__ import annotations

import unicodedata

from .participant_time_split import _labels, validate_participant_time_split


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


def run_identity_guarded_benchmark(dataset, *, split_plan, embargo=0.0, **kwargs):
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
    return run_benchmark(dataset, split_plan=split_plan, embargo=embargo, **kwargs)
