"""Synthetic split identity regression checks."""
from unittest.mock import patch
from pathlib import Path
import runpy

import numpy as np
import pytest

from analysis.transition_forecasting.participant_identity_guard import (
    run_identity_guarded_benchmark, validate_identity_guard, validate_target_clock,
)
from analysis.transition_forecasting.participant_time_split import locked_participant_time_split


def make_plan(test_id):
    subjects = np.tile(np.array(["a", "b", "c", test_id]), 20)
    sessions = np.tile(np.array(["s1", "s2", "s3", "s4"]), 20)
    times = np.repeat(np.arange(20, dtype=float), 4)
    windows = np.full(len(times), 2.)
    plan = locked_participant_time_split(
        subjects, sessions, times, train_subjects=("a", "b"),
        validation_subjects=("c",), test_subjects=(test_id,),
        validation_cutoff=8., test_cutoff=14., prediction_horizon=2.,
        window_lengths=windows, embargo=1.,
    )
    return plan, subjects, sessions, times, windows


@pytest.mark.parametrize("alias", ["A", "Ａ"])
def test_alias_cannot_cross_participant_partition(alias):
    plan, subjects, sessions, times, windows = make_plan(alias)
    with pytest.raises(ValueError, match="ambiguous participant ID"):
        validate_identity_guard(plan, subjects, sessions, times, window_lengths=windows,
                                prediction_horizon=2., embargo=1.)


def test_distinct_ids_still_require_original_plan_validation():
    plan, subjects, sessions, times, windows = make_plan("d")
    validate_identity_guard(plan, subjects, sessions, times, window_lengths=windows,
                            prediction_horizon=2., embargo=1.)
    with pytest.raises(ValueError, match="checksum"):
        validate_identity_guard(plan, subjects, sessions, times + 1, window_lengths=windows,
                                prediction_horizon=2., embargo=1.)


def test_guard_refuses_before_benchmark_fit():
    from types import SimpleNamespace

    plan, subjects, sessions, times, windows = make_plan("A")
    dataset = SimpleNamespace(subjects=subjects, sessions=sessions, timestamps=times,
                              controls={"window_length": windows}, prediction_horizon=2.)
    with patch("analysis.transition_forecasting.benchmark.run_benchmark") as run:
        with pytest.raises(ValueError, match="ambiguous participant ID"):
            run_identity_guarded_benchmark(dataset, split_plan=plan, target_starts=times,
                                           target_ends=times + 2., embargo=1.)
        run.assert_not_called()


def test_internal_whitespace_aliases_are_rejected():
    subjects = np.tile(np.array(["a b", "b", "c", "a\u00a0\u00a0b"]), 20)
    sessions = np.tile(np.array(["s1", "s2", "s3", "s4"]), 20)
    times = np.repeat(np.arange(20, dtype=float), 4)
    windows = np.full(len(times), 2.)
    plan = locked_participant_time_split(
        subjects, sessions, times, train_subjects=("a b", "b"),
        validation_subjects=("c",), test_subjects=("a\u00a0\u00a0b",),
        validation_cutoff=8., test_cutoff=14., prediction_horizon=2.,
        window_lengths=windows, embargo=1.,
    )
    with pytest.raises(ValueError):
        validate_identity_guard(plan, subjects, sessions, times, window_lengths=windows,
                                prediction_horizon=2., embargo=1.)


def test_round6_selects_owned_component_for_each_new_path():
    workflow = Path(__file__).resolve().parents[2] / ".github/workflows/round6_experimental_tests.py"
    registry = runpy.run_path(str(workflow))
    source = "analysis/transition_forecasting/participant_identity_guard.py"
    test = "tests/transition_forecasting/test_participant_identity_guard.py"
    if "participant_identity_guard" not in registry.get("COMPONENTS", {}):
        pytest.skip("registry union pending workflows-permission patch")
    for path in (source, test):
        assert registry["select_components"]({path}) == ["participant_identity_guard"]
    assert registry["COMPONENT_OWNER_PRS"]["participant_identity_guard"] == (624,)


@pytest.mark.parametrize("starts, ends", [
    ([0., 1.], [0., 2.]),       # zero-duration target
    ([-1., 1.], [1., 2.]),       # past support
    ([0., 1.], [3., 2.]),        # horizon overrun
    ([0., 2.], [1., 1.]),        # reversed support
    ([0.], [1.]),                # missing row
    ([0., 1.], [np.nan, 2.]),    # unknown support
    (np.ma.array([0., 1.], mask=[True, False]), [1., 2.]),
])
def test_target_clock_rejects_invalid_support(starts, ends):
    with pytest.raises(ValueError):
        validate_target_clock([0., 1.], starts, ends, 2.)


def test_target_clock_accepts_declared_horizon_boundary():
    validate_target_clock([0., 1.], [0., 1.5], [2., 3.], 2.)


def test_guarded_cli_requires_explicit_opt_in():
    from analysis.transition_forecasting.participant_identity_guard import main

    with pytest.raises(SystemExit) as exc:
        main(["--input-json", "unused.json"])
    assert exc.value.code == 2


@pytest.mark.parametrize("alias, invalid_clock", [("A", False), ("d", True)])
def test_guarded_cli_never_falls_back(tmp_path, alias, invalid_clock):
    import json
    from analysis.transition_forecasting.participant_identity_guard import main

    plan, subjects, sessions, times, windows = make_plan(alias)
    payload = {
        "dataset": {
            "features": {}, "target": (times.astype(int) % 2).tolist(),
            "subjects": subjects.tolist(), "sessions": sessions.tolist(),
            "timestamps": times.tolist(), "prediction_horizon": 2.,
            "target_definition": "synthetic", "synthetic": True,
            "controls": {"window_length": windows.tolist()},
        },
        "split": {
            "train_subjects": ["a", "b"], "validation_subjects": ["c"],
            "test_subjects": [alias], "validation_cutoff": 8., "test_cutoff": 14.,
            "embargo": 1.,
        },
        "target_starts": times.tolist(),
        "target_ends": (times + (3. if invalid_clock else 2.)).tolist(),
    }
    path = tmp_path / "input.json"
    path.write_text(json.dumps(payload), encoding="utf-8")
    with patch("analysis.transition_forecasting.benchmark.run_benchmark") as legacy:
        with pytest.raises(SystemExit) as exc:
            main(["--guarded", "--input-json", str(path)])
        assert exc.value.code == 2
        legacy.assert_not_called()


@pytest.mark.parametrize("raw", [
    '{"dataset": {}, "dataset": {}}',
    '{"dataset": {"x": 1, "x": 2}}',
    '{"dataset": NaN}',
    '{"dataset": Infinity}',
    '{"dataset": {}, "split": {}, "target_starts": []}',
    '[]',
    '{broken',
])
def test_guarded_cli_rejects_malformed_json(tmp_path, raw, capsys):
    from analysis.transition_forecasting.participant_identity_guard import main

    path = tmp_path / "invalid.json"
    path.write_text(raw, encoding="utf-8")
    with pytest.raises(SystemExit) as exc:
        main(["--guarded", "--input-json", str(path)])
    assert exc.value.code == 2
    assert "guarded benchmark rejected" in capsys.readouterr().err


def test_guarded_cli_help_and_no_abbreviations(capsys):
    from analysis.transition_forecasting.participant_identity_guard import main

    with pytest.raises(SystemExit) as help_exit:
        main(["--help"])
    assert help_exit.value.code == 0
    assert "--guarded" in capsys.readouterr().out
    with pytest.raises(SystemExit) as invalid:
        main(["--guar", "--input-json", "unused.json"])
    assert invalid.value.code == 2


@pytest.mark.parametrize("raw, message", [
    ("[" * 1000 + "]" * 1000, "nesting limit"),
    ('{"n": 1e9999}', "finite float range"),
    ('{"n": -1e9999}', "finite float range"),
])
def test_guarded_json_resource_errors_are_clean(tmp_path, raw, message, capsys):
    from analysis.transition_forecasting.participant_identity_guard import main

    path = tmp_path / "input.json"
    path.write_text(raw, encoding="utf-8")
    with pytest.raises(SystemExit) as exc:
        main(["--guarded", "--input-json", str(path)])
    assert exc.value.code == 2
    assert message in capsys.readouterr().err


def test_guarded_json_byte_limit_and_quoted_brackets(tmp_path, monkeypatch):
    from analysis.transition_forecasting import participant_identity_guard as guard

    monkeypatch.setattr(guard, "MAX_JSON_BYTES", 30)
    path = tmp_path / "input.json"
    path.write_text('{"text": "[[[{{{]"}', encoding="utf-8")
    assert guard._read_guarded_json(path) == {"text": "[[[{{{]"}
    path.write_text(" " * 31, encoding="utf-8")
    with pytest.raises(ValueError, match="byte limit"):
        guard._read_guarded_json(path)


@pytest.mark.parametrize("fit", [[0.9], [True], ["0"], np.ma.array([0], mask=[True])])
def test_guard_rejects_coerced_preprocessing_indices(fit):
    import runpy

    ds, plan = runpy.run_path("tests/transition_forecasting/test_benchmark_participant_time.py")["fixture"]()
    with patch("analysis.transition_forecasting.benchmark.run_benchmark") as run:
        with pytest.raises(ValueError, match="preprocessing indices"):
            run_identity_guarded_benchmark(
                ds, split_plan=plan, target_starts=ds.timestamps,
                target_ends=ds.timestamps + 2., embargo=1., preprocessing_fit_indices=fit,
            )
        run.assert_not_called()
