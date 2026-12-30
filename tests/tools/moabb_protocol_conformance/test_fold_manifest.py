"""Synthetic identity-only fold manifests; no MOABB, data or network."""
from copy import deepcopy

import pytest

from tools.moabb_protocol_conformance.folds import FOLD_SCHEMA_VERSION, assess_fold_manifest
from tools.moabb_protocol_conformance.manifest import build_from_candidate_dict


def row(subject, session=None, trial=None, recording=None, window=None):
    return {
        key: value
        for key, value in {
            "subject_id": subject,
            "session_id": session,
            "recording_id": recording,
            "trial_id": trial,
            "window_id": window,
        }.items()
        if value is not None
    }


def manifest(*sides):
    folds = [
        {"fold_id": str(i), "train": train, "test": test}
        for i, (train, test) in enumerate(sides)
    ]
    return {
        "schema_version": FOLD_SCHEMA_VERSION,
        "dataset_id": "synthetic",
        "expected_fold_ids": [f["fold_id"] for f in folds],
        "folds": folds,
    }


def assess(value, policy="cross_subject_leave_one_out", **kwargs):
    return assess_fold_manifest(
        value, split_policy=policy, unit_of_analysis="trial", dataset_id="synthetic", **kwargs
    )


def test_subject_loo_and_fixed_holdout_are_different():
    loo = manifest(([row("a")], [row("b")]), ([row("b")], [row("a")]))
    assert assess(loo)["status"] == "ok"
    holdout = manifest(([row("a"), row("b")], [row("c"), row("d")]))
    assert assess(holdout, "custom_subject_holdout")["status"] == "ok"
    assert "0:loo_requires_one_test_subject" in assess(holdout)["findings"]


def test_subject_overlap_and_repeated_heldout_are_rejected():
    bad = manifest(([row(" a "), row("b")], [row("a")]))
    assert "0:train_test_subject_overlap" in assess(bad)["findings"]
    repeated = manifest(([row("a")], [row("b")]), ([row("a")], [row("b")]))
    assert "1:repeated_test_group_across_folds" in assess(repeated)["findings"]


def test_session_loo_blocks_sessions_not_subjects_or_global_session_names():
    s1, s2 = row("a", "s1"), row("a", "s2")
    value = manifest(([s1], [s2]), ([s2], [s1]))
    assert assess(value, "cross_session_leave_one_out")["status"] == "ok"
    bad = manifest(([s1], [s1]))
    assert "0:train_test_session_overlap" in assess(bad, "cross_session_leave_one_out")["findings"]
    mixed = manifest(([s1], [row("b", "s1")]))
    findings = assess(mixed, "cross_session_leave_one_out")["findings"]
    assert "0:cross_session_requires_one_subject" in findings
    assert "0:train_test_session_overlap" not in findings


def test_within_session_blocks_trials_even_for_different_windows():
    a, b = row("a", "s", "t1"), row("a", "s", "t2")
    assert assess(manifest(([a], [b]), ([b], [a])), "within_session_kfold")["status"] == "ok"
    bad = manifest(([row("a", "s", "t1", window="w1")],
                    [row("a", "s", "t1", window="w2")]))
    assert "0:train_test_trial_overlap" in assess(bad, "within_session_kfold")["findings"]


def test_pooled_sessions_scope_trial_ids_and_recordings():
    a = row("a", "s1", "t1", recording="r1")
    b = row("a", "s2", "t1", recording="r1")
    c = row("a", "s1", "t1", recording="r2")
    value = manifest(([a, c], [b]), ([b], [a, c]))
    assert assess(value, "within_subject_session_pooled_kfold")["status"] == "ok"
    assert "0:within_session_requires_one_session" in assess(value, "within_session_kfold")["findings"]


@pytest.mark.parametrize("policy", ["within_session_kfold", "within_subject_session_pooled_kfold"])
def test_within_subject_rejects_mixed_subjects(policy):
    value = manifest(([row("a", "s", "1")], [row("b", "s", "2")]))
    assert "0:within_subject_requires_one_subject" in assess(value, policy)["findings"]


def test_missing_recording_scope_is_not_assumed_disjoint():
    value = manifest(([row("a", "s", "1", recording="r")], [row("a", "s", "2")]))
    result = assess(value, "within_session_kfold")
    assert result["status"] == "inconclusive"
    assert "mixed_recording_identity_scope" in result["findings"]


@pytest.mark.parametrize(("unit", "finding"), [
    ("subject", "subject_unit_with_within_subject_split"),
    ("session", "0:session_unit_overlaps_train_test"),
    ("recording", "0:recording_unit_overlaps_train_test"),
])
def test_within_split_cannot_establish_independence_of_overlapping_units(unit, finding):
    a, b = row("a", "s", "1", recording="r"), row("a", "s", "2", recording="r")
    result = assess_fold_manifest(
        manifest(([a], [b]), ([b], [a])),
        split_policy="within_session_kfold", unit_of_analysis=unit, dataset_id="synthetic",
    )
    assert result["status"] == "inconclusive"
    assert finding in result["findings"]


def test_cv_requires_complete_observed_partition_and_complement():
    a, b, c = row("a"), row("b"), row("c")
    incomplete = manifest(([a, b], [c]))
    assert "cv_observed_groups_not_all_held_out" in assess(incomplete)["findings"]
    wrong = manifest(([a, b], [c]), ([c], [a]), ([a, c], [b]))
    assert "cv_train_not_population_complement" in assess(wrong)["findings"]
    correct = manifest(([a, b], [c]), ([b, c], [a]), ([a, c], [b]))
    assert assess(correct)["status"] == "ok"


@pytest.mark.parametrize("change, status, finding", [
    (lambda m: m.pop("schema_version"), "inconclusive", "fold_schema_missing"),
    (lambda m: m.update(schema_version="other"), "failed", "fold_schema_mismatch"),
    (lambda m: m.pop("dataset_id"), "inconclusive", "fold_dataset_binding_missing"),
    (lambda m: m.update(dataset_id="other"), "failed", "fold_dataset_mismatch"),
    (lambda m: m.pop("expected_fold_ids"), "inconclusive", "expected_fold_ids_missing"),
    (lambda m: m["expected_fold_ids"].append("missing"), "inconclusive", "expected_folds_missing"),
    (lambda m: m["expected_fold_ids"].pop(), "failed", "unexpected_fold_ids"),
    (lambda m: m["folds"][0].pop("test"), "inconclusive", "0:test_missing"),
    (lambda m: m["folds"][0].update(test=[]), "failed", "0:test_empty"),
    (lambda m: m["folds"].append(deepcopy(m["folds"][0])), "failed", "0:duplicate_fold_id"),
    (lambda m: m["folds"][0]["train"].append(row(" a ")), "failed", "0:train_duplicate_row"),
    (lambda m: m["folds"][0]["train"][0].update(subject_id=True), "failed", "0:train_subject_id_invalid"),
    (lambda m: m["folds"][0]["train"][0].update(extra_id="x"), "failed", "0:train_unknown_id_fields"),
])
def test_invalid_or_missing_evidence(change, status, finding):
    value = manifest(([row("a")], [row("b")]), ([row("b")], [row("a")]))
    change(value)
    result = assess(value)
    assert result["status"] == status
    assert finding in result["findings"]


def test_missing_trial_and_parent_ids_are_not_verified():
    value = manifest(([row("a", "s", "1")], [row("a", "s")]))
    result = assess(value, "within_session_kfold")
    assert result["status"] == "inconclusive"
    assert "0:test_trial_id_missing" in result["findings"]
    value["folds"][0]["test"] = [{"trial_id": "1"}]
    result = assess(value, "within_session_kfold")
    assert result["status"] == "inconclusive"
    assert "0:test_id_parent_missing" in result["findings"]


def test_declarations_cannot_override_observed_ids():
    value = manifest(([row("a")], [row("b")]), ([row("b")], [row("a")]))
    result = assess(value, train_subject_ids=["a"])
    assert result["status"] == "failed"
    assert "1:train_declared_subjects_mismatch" in result["findings"]


def test_explicit_dataset_inventory_bounds_subject_ids():
    value = manifest(([row("a")], [row("b")]), ([row("b")], [row("a")]))
    assert assess(value, dataset_subject_ids=["a", "b", "c"])["status"] == "ok"
    result = assess(value, dataset_subject_ids=["a"])
    assert result["status"] == "failed"
    assert "0:subject_not_in_dataset_inventory" in result["findings"]


@pytest.mark.parametrize("invalid", [True, 7, "a", [None], ["a", " a "]])
def test_malformed_subject_declaration_fails_without_crashing(invalid):
    candidate = {"source_dataset_id": "synthetic", "condition_labels": ["a", "b"]}
    protocol = {
        "protocol_version": "v1", "unit_of_analysis": "subject",
        "split_policy": "custom_subject_holdout", "evaluation_metric": "accuracy",
        "exclusions": [], "train_subject_ids": invalid,
    }
    result = build_from_candidate_dict(candidate, protocol).to_dict()["conformance"]
    assert result["status"] == "failed"
    assert any("declared_train_subjects" in f for f in result["fold_manifest"]["findings"])


def test_missing_manifest_is_inconclusive_end_to_end():
    candidate = {"source_dataset_id": "synthetic", "condition_labels": ["a", "b"]}
    protocol = {
        "protocol_version": "v1", "unit_of_analysis": "subject",
        "split_policy": "cross_subject_leave_one_out", "evaluation_metric": "accuracy",
        "exclusions": [],
    }
    result = build_from_candidate_dict(candidate, protocol).to_dict()["conformance"]
    assert result["status"] == "inconclusive"
    assert result["fold_manifest"]["findings"] == ["fold_manifest_missing"]
    protocol["fold_manifest"] = manifest(([row("a")], [row("b")]), ([row("b")], [row("a")]))
    result = build_from_candidate_dict(candidate, protocol).to_dict()["conformance"]
    assert result["ok"] and result["fold_manifest"]["status"] == "ok"
    protocol["fold_manifest"]["folds"][0]["test"] = [row("a")]
    result = build_from_candidate_dict(candidate, protocol).to_dict()["conformance"]
    assert result["status"] == "failed"
    assert "fold_manifest_failed" in result["violations"]
