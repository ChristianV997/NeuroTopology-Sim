"""Synthetic tests of the standalone joint participant/time split guard."""
from dataclasses import replace
from fractions import Fraction
from itertools import repeat

import numpy as np
import pytest

from analysis.transition_forecasting.participant_time_split import (
    MAX_ROWS, _bounds,
    locked_participant_time_split,
    validate_participant_time_split,
)


def metadata():
    # Each participant spans every time band; a time-only or subject-only
    # partition would therefore violate the joint design.
    subjects = np.tile(np.array(["a", "b", "c", "d"]), 20)
    sessions = np.tile(np.array(["s1", "s2", "s3", "s4"]), 20)
    times = np.repeat(np.arange(20, dtype=float), 4)
    windows = np.full(len(times), 2.)
    return subjects, sessions, times, windows


def make_plan(subjects, sessions, times, windows, **overrides):
    options = dict(train_subjects=("a", "b"), validation_subjects=("c",), test_subjects=("d",),
                   validation_cutoff=8., test_cutoff=14., prediction_horizon=2.,
                   window_lengths=windows, embargo=1.)
    options.update(overrides)
    return locked_participant_time_split(subjects, sessions, times, **options)


def validate(plan, subjects, sessions, times, windows, **overrides):
    options = dict(window_lengths=windows, prediction_horizon=2., embargo=1.)
    options.update(overrides)
    return validate_participant_time_split(plan, subjects, sessions, times, **options)


def test_joint_partition_purges_both_boundaries_and_accounts_for_all_rows():
    subjects, sessions, times, windows = metadata()
    plan = make_plan(subjects, sessions, times, windows)
    validate(plan, subjects, sessions, times, windows)
    split = plan.locked
    tr, va, te = (list(part) for part in (split.train, split.validation, split.test))
    assert set(subjects[tr]) == {"a", "b"}
    assert set(subjects[va]) == {"c"}
    assert set(subjects[te]) == {"d"}
    # The first validation window starts at 6; training targets plus
    # embargo must end by 6. Test windows begin at 12.
    assert set(times[tr]) == {0., 1., 2., 3.}
    assert set(times[va]) == {8., 9.}
    assert min(times[te]) == 14.
    assert max(times[tr] + 3) <= min(times[va] - windows[va])
    assert max(times[va] + 3) <= min(times[te] - windows[te])
    parts = [split.train, split.validation, split.test, split.purged, plan.excluded]
    assert sum(map(len, parts)) == len(times)
    assert len(set().union(*map(set, parts))) == len(times)
    assert split.purged and plan.excluded


def test_shuffled_rows_and_integer_ids_preserve_selected_observations():
    subjects, sessions, times, windows = metadata()
    subjects = np.array([{"a": 0, "b": 1, "c": 2, "d": 3}[s] for s in subjects])
    original = make_plan(subjects, sessions, times, windows, train_subjects=(0, 1),
                         validation_subjects=(2,), test_subjects=(3,))
    order = np.random.default_rng(12).permutation(len(times))
    shuffled = make_plan(subjects[order], sessions[order], times[order], windows[order],
                         train_subjects=(0, 1), validation_subjects=(2,), test_subjects=(3,))
    validate(shuffled, subjects[order], sessions[order], times[order], windows[order])
    for name in ("train", "validation", "test", "purged"):
        assert set(getattr(original.locked, name)) == set(order[list(getattr(shuffled.locked, name))])


@pytest.mark.parametrize("overrides", [
    {"train_subjects": ("a", "c")},
    {"train_subjects": ("a", "a", "b")},
    {"test_subjects": ("unknown",)},
    {"validation_subjects": ()},
    {"validation_cutoff": 14.},
    {"prediction_horizon": 0.},
    {"prediction_horizon": True},
    {"embargo": -1.},
    {"window_lengths": -1.},
    {"window_lengths": np.full(80, np.nan)},
    {"window_lengths": np.ones(79)},
    {"window_lengths": None},
    {"prediction_horizon": 100.},
])
def test_invalid_or_overpurged_design_abstains(overrides):
    args = metadata()
    with pytest.raises(ValueError):
        make_plan(*args, **overrides)


@pytest.mark.parametrize("case", ["duplicate", "overlap", "wrong_role", "omission", "excluded",
                                  "strategy", "unlocked", "horizon", "embargo", "cutoff"])
def test_tampered_plan_rejected(case):
    subjects, sessions, times, windows = metadata()
    plan = make_plan(subjects, sessions, times, windows)
    split = plan.locked
    if case == "duplicate":
        split = replace(split, train=split.train + split.train[:1])
    elif case == "overlap":
        split = replace(split, validation=split.validation + split.train[:1])
    elif case == "wrong_role":
        # Exchange two otherwise valid indices without changing coverage.
        split = replace(split, train=(split.validation[0],) + split.train[1:],
                        validation=(split.train[0],) + split.validation[1:])
    elif case == "omission":
        split = replace(split, train=split.train[1:])
    elif case == "excluded":
        plan = replace(plan, excluded=plan.excluded[1:])
    elif case == "strategy":
        split = replace(split, strategy="unknown")
    elif case == "unlocked":
        split = replace(split, locked=False)
    elif case == "horizon":
        split = replace(split, prediction_horizon=1.)
    elif case == "embargo":
        split = replace(split, embargo=0.)
    else:
        plan = replace(plan, validation_cutoff=15.)
    plan = replace(plan, locked=split)
    with pytest.raises(ValueError):
        validate(plan, subjects, sessions, times, windows)


def test_reintroduced_temporally_purged_row_is_rejected():
    subjects, sessions, times, windows = metadata()
    plan = make_plan(subjects, sessions, times, windows)
    split = plan.locked
    index = next(i for i in split.purged if subjects[i] == "a" and times[i] == 4)
    bad = replace(split, train=split.train + (index,),
                  purged=tuple(i for i in split.purged if i != index))
    with pytest.raises(ValueError, match="deterministic"):
        validate(replace(plan, locked=bad), subjects, sessions, times, windows)


def test_even_membership_preserving_cutoff_change_is_rejected():
    subjects, sessions, times, windows = metadata()
    plan = make_plan(subjects, sessions, times, windows)
    with pytest.raises(ValueError, match="design checksum"):
        validate(replace(plan, validation_cutoff=8.01), subjects, sessions, times, windows)


def test_actual_windows_and_horizon_must_be_revalidated():
    subjects, sessions, times, windows = metadata()
    plan = make_plan(subjects, sessions, times, windows)
    with pytest.raises(ValueError, match="horizon or embargo"):
        validate(plan, subjects, sessions, times, windows, prediction_horizon=1.)
    with pytest.raises(ValueError, match="metadata checksum"):
        validate(plan, subjects, sessions, times, np.full(len(times), 5.))


def test_invalid_identity_and_nonfinite_clock_are_rejected():
    subjects, sessions, times, windows = metadata()
    for bad in (" a", "", None, True, 1.5):
        altered = subjects.astype(object)
        altered[0] = bad
        with pytest.raises(ValueError):
            make_plan(altered, sessions, times, windows)
    altered = times.copy()
    altered[0] = np.inf
    with pytest.raises(ValueError):
        make_plan(subjects, sessions, altered, windows)
    with pytest.raises(ValueError, match="row limit"):
        make_plan(repeat("a", MAX_ROWS + 1), sessions, times, windows)


def test_unrepresentable_horizon_cannot_silently_erase_purge():
    subjects, sessions, times, windows = metadata()
    large_times = 1e16 + times * 4
    with pytest.raises(ValueError, match="precision"):
        make_plan(subjects, sessions, large_times, windows, validation_cutoff=1e16 + 32,
                  test_cutoff=1e16 + 56, prediction_horizon=1., embargo=0.)


def test_large_clock_rounding_up_is_not_mistaken_for_adequate_precision():
    subjects, sessions, times, windows = metadata()
    # At 1e16, +3 rounds to +4: the old nonzero-increment check passed.
    assert (1e16 + 3) - 1e16 == 4
    with pytest.raises(ValueError, match="precision"):
        make_plan(subjects, sessions, 1e16 + times * 4, windows,
                  validation_cutoff=1e16 + 32, test_cutoff=1e16 + 56,
                  prediction_horizon=3., embargo=0.)


def test_bounds_round_outward_against_exact_binary_rationals():
    times = np.array([1e9, 1e9 + .1, 1e9 + .3])
    windows = np.full(3, .1)
    starts, ends = _bounds(times, windows, .1, .1)
    for t, w, start, end in zip(times, windows, starts, ends):
        exact_t, exact_w, duration = map(Fraction.from_float, (float(t), float(w), .1))
        assert Fraction.from_float(float(start)) <= exact_t - exact_w
        assert Fraction.from_float(float(end)) >= exact_t + 2 * duration


@pytest.mark.parametrize("field", ["subjects", "sessions", "times", "windows"])
def test_sidecar_rejects_masked_metadata_before_conversion(field):
    values = dict(zip(("subjects", "sessions", "times", "windows"), metadata()))
    values[field] = np.ma.array(values[field], mask=False)
    with pytest.raises(ValueError):
        make_plan(values["subjects"], values["sessions"], values["times"], values["windows"])


@pytest.mark.parametrize("field", ["timestamp", "window", "prediction_horizon", "embargo",
                                    "validation_cutoff", "test_cutoff"])
def test_lossy_fraction_clock_values_are_rejected(field):
    subjects, sessions, times, windows = metadata()
    options = {}
    bad = Fraction(1, 10)
    if field == "timestamp":
        times = list(times)
        times[0] = bad
    elif field == "window":
        windows = list(windows)
        windows[0] = bad
    else:
        options[field] = bad
    with pytest.raises(ValueError, match="represented exactly"):
        make_plan(subjects, sessions, times, windows, **options)


def test_exact_binary_fraction_is_accepted_and_revalidated():
    subjects, sessions, times, windows = metadata()
    plan = make_plan(subjects, sessions, times, windows, prediction_horizon=Fraction(2),
                     embargo=Fraction(1))
    validate(plan, subjects, sessions, times, windows, prediction_horizon=Fraction(2), embargo=Fraction(1))
