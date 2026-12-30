"""Optional conservative identity guard for participant-time split declarations.

Reject ambiguous spellings rather than silently merging distinct participants.
This checks declared IDs, not real-world identity or source authenticity.
"""
from __future__ import annotations

import unicodedata

from .participant_time_split import _bounds, _labels, _vector, validate_participant_time_split

__all__ = ["validate_identity_guard", "validate_target_clock", "run_identity_guarded_benchmark"]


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


def _unique_json_object(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError(f"duplicate JSON key: {key}")
        result[key] = value
    return result


def _reject_json_constant(value):
    raise ValueError(f"non-finite JSON constant: {value}")


def main(argv=None):
    """Explicit guarded CLI. No legacy fallback is available in this module."""
    import argparse
    import json
    from pathlib import Path

    from .benchmark import BenchmarkDataset
    from .participant_time_split import locked_participant_time_split

    parser = argparse.ArgumentParser(description="Run the opt-in identity/clock guarded benchmark",
                                     allow_abbrev=False)
    parser.add_argument("--guarded", action="store_true", required=True)
    parser.add_argument("--input-json", type=Path, required=True)
    args = parser.parse_args(argv)
    try:
        payload = json.loads(args.input_json.read_text(encoding="utf-8"),
                             object_pairs_hook=_unique_json_object,
                             parse_constant=_reject_json_constant)
        if not isinstance(payload, dict):
            raise ValueError("input must be an object")
        required = {"dataset", "split", "target_starts", "target_ends"}
        if set(payload) != required:
            raise ValueError("guarded input requires exactly dataset, split, target_starts, target_ends")
        dataset = BenchmarkDataset(**payload["dataset"])
        split = payload["split"]
        if not isinstance(split, dict) or "embargo" not in split:
            raise ValueError("split must declare embargo")
        windows = dataset.controls.get("window_length")
        if windows is None:
            raise ValueError("window_length required")
        plan = locked_participant_time_split(
            dataset.subjects, dataset.sessions, dataset.timestamps,
            prediction_horizon=dataset.prediction_horizon, window_lengths=windows, **split,
        )
        report = run_identity_guarded_benchmark(
            dataset, split_plan=plan, target_starts=payload["target_starts"],
            target_ends=payload["target_ends"], embargo=split["embargo"],
        )
        print(report.to_json())
        return 2 if report.status in {"INVALID_INPUT", "LEAKAGE_DETECTED", "INSUFFICIENT_DATA"} else 0
    except (OSError, ValueError, TypeError, KeyError, AttributeError) as exc:
        parser.exit(2, f"guarded benchmark rejected input: {exc}\n")


if __name__ == "__main__":
    raise SystemExit(main())
