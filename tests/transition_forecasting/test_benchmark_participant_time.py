"""End-to-end synthetic tests for opt-in participant/time benchmark plans."""
from dataclasses import replace
import hashlib
import json

import numpy as np
import pytest

from analysis.transition_forecasting import BenchmarkDataset, ForecastStatus, run_benchmark
from analysis.transition_forecasting import benchmark
from analysis.transition_forecasting.participant_time_split import locked_participant_time_split


def fixture():
    subjects = np.tile(np.array(["a", "b", "c", "d"]), 20)
    sessions = np.tile(np.array(["s1", "s2", "s3", "s4"]), 20)
    times = np.repeat(np.arange(20, dtype=float), 4)
    windows = np.full(len(times), 2.)
    rows = np.arange(len(times), dtype=float)
    rng = np.random.default_rng(41)
    features = {name: np.column_stack([rows, rng.normal(size=len(rows))])
                for name in ("psd", "pairwise_fc", "triadic_fc", "directed_hypergraph")}
    dataset = BenchmarkDataset(
        features=features, target=(times.astype(int) % 2), subjects=subjects,
        sessions=sessions, timestamps=times, prediction_horizon=2.,
        target_definition="synthetic transition", synthetic=True,
        controls={"window_length": windows},
        feature_times={name: times.copy() for name in features},
        control_times={"window_length": times.copy()},
    )
    plan = locked_participant_time_split(
        subjects, sessions, times, train_subjects=("a", "b"), validation_subjects=("c",),
        test_subjects=("d",), validation_cutoff=8., test_cutoff=14.,
        prediction_horizon=2., window_lengths=windows, embargo=1.,
    )
    return dataset, plan


def test_exact_explicit_indices_drive_scaling_fitting_and_scoring(monkeypatch):
    dataset, plan = fixture()
    train, val, test = map(list, (plan.locked.train, plan.locked.validation, plan.locked.test))
    design_calls, fit_calls = [], []
    original_design, original_fit = benchmark._design_matrix, benchmark._fit_predict

    def design(data, family, indices):
        design_calls.append(tuple(indices))
        return original_design(data, family, indices)

    def fit(x_train, y_train, x_eval, reg):
        fit_calls.append((x_train[:, 0].copy(), y_train.copy(), x_eval[:, 0].copy()))
        return original_fit(x_train, y_train, x_eval, reg)

    def forbidden(*args, **kwargs):
        raise AssertionError("legacy split or row-IID inference used")

    monkeypatch.setattr(benchmark, "locked_split", forbidden)
    monkeypatch.setattr(benchmark, "_design_matrix", design)
    monkeypatch.setattr(benchmark, "_fit_predict", fit)
    monkeypatch.setattr(benchmark, "_gain_p_value", forbidden)
    monkeypatch.setattr(benchmark, "_bootstrap_ci", forbidden)
    monkeypatch.setattr(benchmark, "_null_target", forbidden)
    report = run_benchmark(dataset, split_plan=plan, embargo=1., regularization_grid=(.1,))
    assert report.status == ForecastStatus.SYNTHETIC_DEMO_ONLY.value
    assert design_calls == [tuple(train)] * 4
    assert len(fit_calls) == 8
    marker = dataset.features["psd"][:, 0]
    scaled = (marker - marker[train].mean()) / marker[train].std()
    for i, (x_train, y_train, x_eval) in enumerate(fit_calls):
        np.testing.assert_allclose(x_train, scaled[train])
        np.testing.assert_array_equal(y_train, dataset.target[train])
        np.testing.assert_allclose(x_eval, scaled[val if i % 2 == 0 else test])
    payload = report.to_dict()
    assert payload["subject_session_split"]["train"] == train
    assert payload["subject_session_split"]["validation"] == val
    assert payload["subject_session_split"]["test"] == test
    assert payload["subject_session_split"]["metadata_checksum"] == plan.metadata_checksum
    for result in payload["results"]:
        assert result["permutation_p_value"] is None
        assert result["confidence_interval"] is None
        assert result["inference_reason"] == benchmark.DEPENDENT_ROWS_REASON
    for null in payload["null_comparisons"].values():
        assert null["log_loss"] is None and null["reason"] == benchmark.DEPENDENT_ROWS_REASON
    checksum = payload.pop("checksum")
    assert hashlib.sha256(benchmark._canonical_json(payload).encode()).hexdigest() == checksum
    json.loads(report.to_json())


@pytest.mark.parametrize("case", ["window", "horizon", "embargo", "time", "subject", "session",
                                  "missing_window", "feature_window", "legacy_options", "fit_indices"])
def test_independent_metadata_mismatch_blocks_before_fitting(case, monkeypatch):
    dataset, plan = fixture()
    options = dict(split_plan=plan, embargo=1.)
    if case == "window":
        dataset.controls = {"window_length": np.full(dataset.n_rows, 1.)}  # even a safe-looking shrink
    elif case == "horizon":
        dataset.prediction_horizon = 1.
    elif case == "embargo":
        options["embargo"] = 0.
    elif case == "time":
        dataset.timestamps = dataset.timestamps + .01
    elif case == "subject":
        dataset.subjects = dataset.subjects.copy()
        dataset.subjects[0] = "b"
    elif case == "session":
        dataset.sessions = dataset.sessions.copy()
        dataset.sessions[0] = "s2"
    elif case == "missing_window":
        dataset.controls = {}
    elif case == "feature_window":
        dataset.feature_times = {k: v - 3 for k, v in dataset.feature_times.items()}
    elif case == "legacy_options":
        options["cutoff"] = 14.
    elif case == "fit_indices":
        options["preprocessing_fit_indices"] = list(plan.locked.test)

    def forbidden(*args, **kwargs):
        raise AssertionError("fitting must not start after a failed validation")

    monkeypatch.setattr(benchmark, "_design_matrix", forbidden)
    report = run_benchmark(dataset, **options)
    assert report.status in (ForecastStatus.LEAKAGE_DETECTED.value, ForecastStatus.INVALID_INPUT.value)
    assert not report.results
    assert report.adjudication["status"] == "BLOCKED"


def test_legacy_path_keeps_existing_inference_and_serialized_shape(monkeypatch):
    dataset, _ = fixture()
    calls = []
    monkeypatch.setattr(benchmark, "_gain_p_value", lambda *args: calls.append("p") or .25)
    monkeypatch.setattr(benchmark, "_bootstrap_ci", lambda *args: calls.append("ci") or (0., .1))
    report = run_benchmark(dataset, regularization_grid=(.1,))
    assert report.status == ForecastStatus.SYNTHETIC_DEMO_ONLY.value
    assert calls == ["p", "ci"] * 3
    assert all("inference_reason" not in result for result in report.to_dict()["results"])
    assert all(value["log_loss"] is not None for value in report.null_comparisons.values())


@pytest.mark.parametrize("control", ["window_length", "arousal", "respiration", "cardiac", "autonomic",
                                     "sampling_rate", "pairwise_feature_count", "feature_dim"])
@pytest.mark.parametrize("case", ["missing", "future", "too_old", "masked"])
def test_every_predictive_control_requires_causal_lineage(control, case, monkeypatch):
    dataset, plan = fixture()
    times = dataset.timestamps.copy()
    dataset.controls = {**dataset.controls, control: np.full(dataset.n_rows, 2.)}
    dataset.control_times = {**dataset.control_times, control: times.copy()}
    if case == "missing":
        del dataset.control_times[control]
    elif case == "future":
        dataset.control_times[control] = times + .5
    elif case == "too_old":
        dataset.control_times[control] = times - 3
    else:
        dataset.control_times[control] = np.ma.array(times, mask=False)
    monkeypatch.setattr(benchmark, "_design_matrix", lambda *a: pytest.fail("fit after invalid lineage"))
    report = run_benchmark(dataset, split_plan=plan, embargo=1.)
    assert report.status in (ForecastStatus.INVALID_INPUT.value, ForecastStatus.LEAKAGE_DETECTED.value)
    assert not report.results


@pytest.mark.parametrize("field", ["target", "subjects", "sessions", "timestamps", "prediction_horizon",
                                   "features", "controls", "feature_times", "control_times"])
def test_masks_rejected_before_any_dataset_coercion(field, monkeypatch):
    dataset, plan = fixture()
    value = getattr(dataset, field)
    if isinstance(value, dict):
        key = next(iter(value))
        setattr(dataset, field, {**value, key: np.ma.array(value[key], mask=False)})
    else:
        setattr(dataset, field, np.ma.array(value, mask=False))
    monkeypatch.setattr(benchmark.BenchmarkDataset, "validate", lambda self: pytest.fail("coerced masked input"))
    monkeypatch.setattr(benchmark, "_safe_dataset_checksum", lambda *a: pytest.fail("checksummed masked input"))
    report = run_benchmark(dataset, split_plan=plan, embargo=1.)
    assert report.status == ForecastStatus.INVALID_INPUT.value
    assert "masked" in report.adjudication["reason"]
    assert report.dataset_checksum == ""
    json.loads(report.to_json())


def test_cherry_picked_plan_blocked_before_fitting(monkeypatch):
    dataset, plan = fixture()
    split = plan.locked
    plan = replace(plan, locked=replace(split, train=split.train[1:], purged=split.purged + split.train[:1]))
    monkeypatch.setattr(benchmark, "_design_matrix", lambda *a: pytest.fail("fit after cherry-pick"))
    report = run_benchmark(dataset, split_plan=plan, embargo=1.)
    assert report.status == ForecastStatus.LEAKAGE_DETECTED.value
    assert "deterministic" in report.adjudication["reason"]


def test_valid_control_lineage_is_bound_to_dataset_identity():
    dataset, plan = fixture()
    names = benchmark.PREDICTIVE_CONTROL_KEYS
    dataset.controls = {name: np.full(dataset.n_rows, 2.) for name in names}
    dataset.control_times = {name: dataset.timestamps.copy() for name in names}
    before = dataset.checksum()
    dataset.control_times["arousal"][0] -= .5
    assert dataset.checksum() != before
    report = run_benchmark(dataset, split_plan=plan, embargo=1., regularization_grid=(.1,))
    assert report.status == ForecastStatus.SYNTHETIC_DEMO_ONLY.value
    assert "arousal" in report.results[0].controls_used


def test_nested_mask_is_not_silently_unmasked():
    dataset, plan = fixture()
    dataset.control_times = {"window_length": [np.ma.masked] + list(dataset.timestamps[1:])}
    report = run_benchmark(dataset, split_plan=plan, embargo=1.)
    assert report.status == ForecastStatus.INVALID_INPUT.value
    assert "masked" in report.adjudication["reason"]


@pytest.mark.parametrize("opt_in", [False, True])
@pytest.mark.parametrize("horizon", [None, float("nan"), float("inf"), -1., [2.], "bad"])
def test_invalid_horizon_reports_without_reconverting_it(opt_in, horizon):
    dataset, plan = fixture()
    dataset.prediction_horizon = horizon
    report = run_benchmark(dataset, **(dict(split_plan=plan, embargo=1.) if opt_in else {}))
    assert report.status == ForecastStatus.INVALID_INPUT.value
    assert report.prediction_horizon is None
    assert not report.results
    json.loads(report.to_json())


@pytest.mark.parametrize("target", [0, np.array(1), [[0, 1]], None])
def test_nonvector_target_is_a_blocked_report(target):
    dataset, plan = fixture()
    dataset.target = target
    report = run_benchmark(dataset, split_plan=plan, embargo=1.)
    assert report.status == ForecastStatus.INVALID_INPUT.value
    assert not report.results
    json.loads(report.to_json())


@pytest.mark.parametrize("grid", [None, 1., "0.1", (), [None], [float("nan")], [float("inf")],
                                  [0], [-1], [True], [[.1]], ["bad"]])
def test_invalid_regularization_grid_is_blocked_before_fitting(grid, monkeypatch):
    dataset, plan = fixture()
    monkeypatch.setattr(benchmark, "_design_matrix", lambda *a: pytest.fail("fit after invalid grid"))
    report = run_benchmark(dataset, split_plan=plan, embargo=1., regularization_grid=grid)
    assert report.status == ForecastStatus.INVALID_INPUT.value
    assert "regularization_grid" in report.adjudication["reason"]


@pytest.mark.parametrize("name", ["pairwise_feature_count", "feature_dim"])
def test_single_column_scalar_controls_match_vector_controls(name):
    dataset, plan = fixture()
    values = np.arange(dataset.n_rows, dtype=float)
    dataset.control_times = {**dataset.control_times, name: dataset.timestamps.copy()}
    dataset.controls = {**dataset.controls, name: values}
    vector = run_benchmark(dataset, split_plan=plan, embargo=1., regularization_grid=(.1,))
    dataset.controls = {**dataset.controls, name: values[:, None]}
    column = run_benchmark(dataset, split_plan=plan, embargo=1., regularization_grid=(.1,))
    assert column.status == ForecastStatus.SYNTHETIC_DEMO_ONLY.value
    assert [r.log_loss for r in column.results] == [r.log_loss for r in vector.results]
    dataset.controls = {**dataset.controls, name: np.column_stack([values, values])}
    assert run_benchmark(dataset, split_plan=plan, embargo=1.).status == ForecastStatus.INVALID_INPUT.value
