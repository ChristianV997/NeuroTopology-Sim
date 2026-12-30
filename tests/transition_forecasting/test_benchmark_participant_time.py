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
    )
    plan = locked_participant_time_split(
        subjects, sessions, times, train_subjects=("a", "b"), validation_subjects=("c",),
        test_subjects=("d",), validation_cutoff=8., test_cutoff=14.,
        prediction_horizon=2., window_lengths=windows, embargo=1.,
    )
    return dataset, plan


def test_exact_explicit_indices_drive_scaling_fitting_and_scoring(monkeypatch):
    dataset, plan = fixture()
    # A valid but deliberately smaller training set proves the benchmark does
    # not regenerate the sidecar's default split or use excluded rows.
    split = plan.locked
    removed = split.train[0]
    plan = replace(plan, locked=replace(split, train=split.train[1:], purged=split.purged + (removed,)))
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
